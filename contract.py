"""输出契约自检（成员3 · AI 匹配引擎）。

引擎结果要经成员1 透传、成员2 直接渲染，所以上线前自检比出错后排查便宜。
``validate_result`` 不依赖第三方库，返回问题清单（空列表 = 合规）：

* 接口规范 §4.4 的 ``matches_by_category`` / ``recommendedGroup`` 必须存在且形状正确；
* 每个匹配项必须有 ``supply`` / ``score`` / ``dimensions`` / ``reasons`` / ``excluded``；
* ``dimensions`` 四个维度齐全且在 0~1；
* ``excluded`` 项必须 ``score == 0`` 且 ``compatibility == 0``；
* 同品类内兼容项按分数降序、被排除项排在最后；
* ``recommendedGroup`` 的每个 id 必须是对应品类第一名且未被排除；
* 整个结果必须可 JSON 序列化（UTF-8）。
"""

from __future__ import annotations

import json

__all__ = ["validate_result", "validate_contract", "assert_valid"]

_REQUIRED_ITEM_KEYS = ("supply", "score", "dimensions", "reasons", "excluded")
_DIMENSIONS = ("cost", "profit", "efficiency", "compatibility")


def validate_contract(result: dict) -> list[str]:
    """只校验接口规范 §4.4 的契约字段。"""
    problems: list[str] = []
    if not isinstance(result, dict):
        return ["结果不是对象"]

    matches = result.get("matches_by_category")
    if not isinstance(matches, dict):
        return ["缺少 matches_by_category 或类型不是对象"]

    recommended = result.get("recommendedGroup")
    if not isinstance(recommended, list):
        problems.append("缺少 recommendedGroup 或类型不是数组")
        recommended = []

    for category, ranked in matches.items():
        if not isinstance(ranked, list):
            problems.append(f"{category}: 匹配项不是数组")
            continue
        previous_score = None
        seen_excluded = False
        for index, item in enumerate(ranked):
            where = f"{category}[{index}]"
            if not isinstance(item, dict):
                problems.append(f"{where}: 匹配项不是对象")
                continue
            for key in _REQUIRED_ITEM_KEYS:
                if key not in item:
                    problems.append(f"{where}: 缺少字段 {key}")
            supply = item.get("supply")
            if not isinstance(supply, dict) or not supply.get("id"):
                problems.append(f"{where}: supply 必须内嵌完整供给对象且带 id")
            if not isinstance(item.get("reasons"), list) or not item["reasons"]:
                problems.append(f"{where}: reasons 必须是非空字符串数组")
            dimensions = item.get("dimensions")
            if not isinstance(dimensions, dict):
                problems.append(f"{where}: dimensions 不是对象")
            else:
                for name in _DIMENSIONS:
                    value = dimensions.get(name)
                    if not isinstance(value, (int, float)):
                        problems.append(f"{where}: dimensions.{name} 缺失或不是数值")
                    elif not 0 <= float(value) <= 1:
                        problems.append(f"{where}: dimensions.{name}={value} 超出 0~1")
            score = item.get("score")
            if not isinstance(score, (int, float)) or not 0 <= float(score) <= 1:
                problems.append(f"{where}: score 必须是 0~1 的数值")
            if item.get("excluded"):
                seen_excluded = True
                if float(score or 0) != 0:
                    problems.append(f"{where}: 被排除项的 score 必须为 0")
                if isinstance(dimensions, dict) and float(dimensions.get("compatibility", 1)) != 0:
                    problems.append(f"{where}: 被排除项的 compatibility 必须为 0")
            else:
                if seen_excluded:
                    problems.append(f"{where}: 兼容项不能排在被排除项之后")
                if previous_score is not None and float(score) > float(previous_score) + 1e-9:
                    problems.append(f"{where}: 同品类未按得分降序排列")
                previous_score = score

        first = ranked[0] if ranked else None
        top_id = first["supply"]["id"] if first and not first["excluded"] and isinstance(first.get("supply"), dict) else None
        in_group = [sid for sid in recommended if any(
            isinstance(item.get("supply"), dict) and item["supply"].get("id") == sid for item in ranked
        )]
        if top_id and top_id not in recommended:
            problems.append(f"{category}: 第一名 {top_id} 未进入 recommendedGroup")
        if not top_id and in_group:
            problems.append(f"{category}: 无可用第一名但 recommendedGroup 收录了 {in_group}")
        if len(in_group) > 1:
            problems.append(f"{category}: recommendedGroup 同品类收录了多个 id {in_group}")
    return problems


def validate_result(result: dict) -> list[str]:
    """校验标准化输出：契约字段 + 扩展字段 + JSON 可序列化。"""
    problems = validate_contract(result)
    if not isinstance(result, dict):
        return problems

    engine = result.get("engine")
    if not isinstance(engine, dict) or not engine.get("version"):
        problems.append("缺少 engine.version")
    if result.get("status") not in {"ready", "partial", "needs_input"}:
        problems.append(f"status 取值非法：{result.get('status')!r}")
    for key in ("plans", "unmet", "openQuestions"):
        if not isinstance(result.get(key), list):
            problems.append(f"{key} 必须是数组")
    explanations = result.get("explanations")
    if not isinstance(explanations, dict) or not isinstance(explanations.get("byCategory"), dict):
        problems.append("explanations.byCategory 必须是对象")

    for index, plan in enumerate(result.get("plans") or []):
        where = f"plans[{index}]"
        if not isinstance(plan, dict):
            problems.append(f"{where}: 方案不是对象")
            continue
        for key in ("planId", "label", "lines", "totalAmount", "quantities", "supplyIds"):
            if key not in plan:
                problems.append(f"{where}: 缺少字段 {key}")
        lines = plan.get("lines") or []
        total = round(sum(float(line.get("subtotal", 0)) for line in lines), 2)
        if abs(total - float(plan.get("totalAmount", 0))) > 0.01:
            problems.append(f"{where}: totalAmount 与逐行小计之和不一致（{plan.get('totalAmount')} vs {total}）")
        for line in lines:
            expected = round(float(line.get("unitPrice", 0)) * int(line.get("quantity", 0)), 2)
            if abs(expected - float(line.get("subtotal", 0))) > 0.01:
                problems.append(f"{where}: {line.get('supplyId')} 小计应为 {expected}")
            if int(line.get("quantity", 0)) <= 0:
                problems.append(f"{where}: {line.get('supplyId')} 数量必须为正整数")
        if set(plan.get("quantities") or {}) != {line.get("supplyId") for line in lines}:
            problems.append(f"{where}: quantities 的键与报价行不一致")

    try:
        json.dumps(result, ensure_ascii=False)
    except (TypeError, ValueError) as exc:
        problems.append(f"结果无法 JSON 序列化：{exc}")
    return problems


def assert_valid(result: dict) -> dict:
    """自检不通过就抛错，便于在 CI 或联调脚本里当断言使用。"""
    problems = validate_result(result)
    if problems:
        raise ValueError("引擎输出不符合契约：\n- " + "\n- ".join(problems))
    return result
