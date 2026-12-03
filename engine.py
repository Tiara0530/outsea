"""匹配引擎主流程（成员3 · AI 匹配引擎）。

对外两个入口：

* ``match_contract(demand, supplies)``：只返回接口规范 §4.4 的两个契约字段
  （``matches_by_category`` / ``recommendedGroup``），可直接替换
  ``backend/app/engine.py`` 的 ``match``，strict 模式下结果逐字段一致。
* ``match(demand, supplies)``：返回标准化 JSON，在契约字段之外附带组合方案
  ``plans``、未覆盖品类 ``unmet``、待询问题 ``openQuestions`` 与理由
  ``explanations``，供成员1 透传、成员2 展示。

契约字段的键名、取值与排序规则不随模式变化；扩展字段都是新增键，老客户端忽略即可。
"""

from __future__ import annotations

from datetime import datetime, timezone

from . import combos as combos_mod
from . import reasons as reasons_mod
from .compatibility import check as compat_check
from .scoring import WEIGHTS, normalize_higher_is_better, raw_metrics, weighted_score

__all__ = ["ENGINE_NAME", "ENGINE_VERSION", "match", "match_contract", "evaluate_category"]

ENGINE_NAME = "outsea-ai-engine"
ENGINE_VERSION = "1.0.0"


def _base_reasons(supply: dict, metrics: dict) -> list[str]:
    """与原引擎一致的四条理由文案（前端已按这些关键字渲染标签）。"""
    return [
        "规格匹配",
        "交期" + ("满足" if metrics["lead_ok"] else "偏长"),
        "MOQ" + ("满足" if metrics["moq_ok"] else "不满足"),
        "单价" + str(supply.get("price")),
    ]


def _gaps(metrics: dict) -> list[str]:
    gaps = []
    if not metrics["lead_ok"]:
        gaps.append(f"交期 {metrics['lead_time']} 天超过剩余 {max(metrics['days_to_deadline'], 0)} 天")
    if not metrics["moq_ok"]:
        gaps.append(f"起订量 {metrics['moq']} 高于需求量 {metrics['quantity']}")
    if not metrics["stock_ok"]:
        gaps.append(f"可供 {metrics['stock']} 件不足需求量 {metrics['quantity']}，需拆单或确认产能")
    return gaps


def evaluate_category(
    demand: dict,
    candidates: list,
    *,
    category: str,
    mode: str = "strict",
    now: datetime | None = None,
) -> list[dict]:
    """对单个品类的候选供给打分排序，返回匹配项数组（兼容在前、被排除在后）。"""
    required = (demand.get("components") or {}).get(category, "")
    compatible, excluded = [], []
    for supply in candidates:
        metrics = raw_metrics(demand, supply, now=now)
        verdict = compat_check(required, supply.get("specs", ""), category=category, mode=mode)
        (compatible if verdict["ok"] else excluded).append((supply, metrics, verdict))

    ranked: list[dict] = []
    if compatible:
        cost_n = normalize_higher_is_better([m["cost_raw"] for _, m, _ in compatible])
        profit_n = normalize_higher_is_better([m["profit_raw"] for _, m, _ in compatible])
        for index, (supply, metrics, verdict) in enumerate(compatible):
            dimensions = {
                "cost": cost_n[index],
                "profit": profit_n[index],
                "efficiency": round(metrics["efficiency"], 2),
                "compatibility": 1.0,
            }
            ranked.append(
                {
                    "supply": supply,
                    "score": weighted_score(dimensions),
                    "dimensions": dimensions,
                    "reasons": _base_reasons(supply, metrics),
                    "excluded": False,
                    # —— 以下为扩展字段 ——
                    "supplyId": supply.get("id"),
                    "subtotal": round(metrics["cost_raw"], 2),
                    "gaps": _gaps(metrics),
                    "compatibility": {
                        "ok": True,
                        "rule": verdict["rule"],
                        "notes": verdict["notes"],
                    },
                }
            )
        ranked.sort(key=lambda item: (-item["score"], item["supply"].get("price", 0)))

    for supply, metrics, verdict in excluded:
        ranked.append(
            {
                "supply": supply,
                "score": 0.0,
                "dimensions": {
                    "cost": 0.0,
                    "profit": 0.0,
                    "efficiency": round(metrics["efficiency"], 2),
                    "compatibility": 0.0,
                },
                "reasons": ["规格不匹配，已排除"],
                "excluded": True,
                "supplyId": supply.get("id"),
                "subtotal": round(metrics["cost_raw"], 2),
                "gaps": _gaps(metrics),
                "compatibility": {
                    "ok": False,
                    "rule": verdict["rule"],
                    "missing": verdict["missing"],
                    "gap": verdict["gap"] or f"需求要求 {required}，其规格为 {supply.get('specs', '')}",
                },
            }
        )
    return ranked


def _core(demand: dict, supplies, *, mode: str, now: datetime | None, drop_inactive: bool) -> dict:
    pool: dict[str, list] = {}
    for supply in supplies or []:
        if drop_inactive and str(supply.get("status", "active")) != "active":
            continue
        pool.setdefault(str(supply.get("category", "")), []).append(supply)

    matches_by_category: dict[str, list] = {}
    recommended: list[str] = []
    for category in (demand.get("components") or {}).keys():
        candidates = pool.get(category, [])
        if not candidates:
            matches_by_category[category] = []
            continue
        ranked = evaluate_category(demand, candidates, category=category, mode=mode, now=now)
        matches_by_category[category] = ranked
        if ranked and not ranked[0]["excluded"]:
            recommended.append(ranked[0]["supply"]["id"])
    return {"matches_by_category": matches_by_category, "recommendedGroup": recommended}


def match_contract(
    demand: dict,
    supplies,
    *,
    mode: str = "strict",
    now: datetime | None = None,
    drop_inactive: bool = False,
) -> dict:
    """接口规范 §4.4 的最小返回体，供后端直接替换原 ``engine.match``。"""
    return _core(demand, supplies, mode=mode, now=now, drop_inactive=drop_inactive)


def _unmet(demand: dict, matches_by_category: dict) -> list[dict]:
    unmet = []
    for category, ranked in matches_by_category.items():
        if any(not item["excluded"] for item in ranked):
            continue
        required = (demand.get("components") or {}).get(category, "")
        if not ranked:
            reason, excluded_ids = "该品类暂无供应商上架", []
        else:
            reason = "全部候选规格不匹配，已排除"
            excluded_ids = [item["supply"].get("id") for item in ranked]
        unmet.append(
            {
                "category": category,
                "required": required,
                "reason": reason,
                "candidates": len(ranked),
                "excludedSupplyIds": excluded_ids,
            }
        )
    return unmet


def _status(demand: dict, result: dict, plans: list, questions: list) -> str:
    """``ready`` 可直接询价；``partial`` 有候选但有待确认项；``needs_input`` 必须先补条件。"""
    if not (demand.get("components") or {}):
        return "needs_input"
    if not result["recommendedGroup"] or not plans:
        return "needs_input"
    return "partial" if questions else "ready"


def match(
    demand: dict,
    supplies,
    *,
    mode: str = "strict",
    now: datetime | None = None,
    drop_inactive: bool = False,
    allow_split: bool = True,
    llm=None,
) -> dict:
    """标准化输出：契约字段 + 组合方案 + 未覆盖品类 + 待询问题 + 理由。"""
    evaluated_at = (now or datetime.now()).isoformat(timespec="seconds")
    result = _core(demand, supplies, mode=mode, now=now, drop_inactive=drop_inactive)
    unmet = _unmet(demand, result["matches_by_category"])
    plans = combos_mod.build_plans(
        demand,
        result["matches_by_category"],
        mode=mode,
        allow_split=allow_split,
    )
    explanations = reasons_mod.explain_match(demand, result, llm=llm)
    questions = reasons_mod.open_questions(demand, result, unmet=unmet, plans=plans, now=now)
    return {
        "engine": {
            "name": ENGINE_NAME,
            "version": ENGINE_VERSION,
            "mode": mode,
            "weights": dict(WEIGHTS),
            "evaluatedAt": evaluated_at,
            "generatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        },
        "status": _status(demand, result, plans, questions),
        "demand": {
            "id": demand.get("id"),
            "product": demand.get("product", ""),
            "quantity": int(demand.get("quantity", 1) or 1),
            "budget": demand.get("budget", 0),
            "deadline": demand.get("deadline", ""),
            "categories": list((demand.get("components") or {}).keys()),
        },
        "matches_by_category": result["matches_by_category"],
        "recommendedGroup": result["recommendedGroup"],
        "plans": plans,
        "unmet": unmet,
        "openQuestions": questions,
        "explanations": explanations,
    }
