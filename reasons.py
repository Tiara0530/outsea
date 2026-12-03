"""匹配理由与待询问题（成员3 · AI 匹配引擎）。

原则（沿用本角色先前草稿并扩展到组合方案）：

1. 默认用模板拼句子，数字全部取自打分结果，不依赖大模型。
2. 传入 ``llm(prompt) -> str`` 时让模型润色；润色文本一旦出现原文没有的数字就丢弃，
   回退模板。任何异常也回退模板，保证演示稳定。
3. 不确定的条件不写成结论，改写进 ``open_questions``（待向厂商确认）。
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Callable, Optional

from .scoring import days_until

__all__ = ["explain_match", "template_text", "plan_reasons", "open_questions", "LLM_PROMPT"]


def _name(supply: dict) -> str:
    return str(supply.get("supplierId") or supply.get("name") or supply.get("id", "?"))


def _money(value) -> str:
    try:
        value = float(value)
        return f"{int(value):,}" if value == int(value) else f"{value:,.2f}"
    except (TypeError, ValueError):
        return str(value)


def _facts(category: str, ranked: list, required: str) -> dict:
    if not ranked:
        return {"category": category, "empty": True}
    ok = [item for item in ranked if not item["excluded"]]
    bad = [item for item in ranked if item["excluded"]]
    facts = {
        "category": category,
        "required": required,
        "empty": False,
        "winner": None,
        "runner_up": None,
        "excluded": [],
    }
    if ok:
        supply = ok[0]["supply"]
        facts["winner"] = {
            "id": supply.get("id"),
            "name": _name(supply),
            "price": supply.get("price"),
            "leadTime": supply.get("leadTime"),
            "moq": supply.get("moq"),
            "score": ok[0]["score"],
            "reasons": ok[0]["reasons"],
            "tie": len(ok) > 1 and ok[0]["score"] == ok[1]["score"],
        }
    if len(ok) > 1:
        supply = ok[1]["supply"]
        facts["runner_up"] = {
            "id": supply.get("id"),
            "name": _name(supply),
            "price": supply.get("price"),
            "leadTime": supply.get("leadTime"),
            "score": ok[1]["score"],
        }
    for item in bad:
        supply = item["supply"]
        facts["excluded"].append(
            {
                "id": supply.get("id"),
                "name": _name(supply),
                "specs": supply.get("specs", ""),
                "gap": (item.get("compatibility") or {}).get("gap", ""),
            }
        )
    return facts


def template_text(facts: dict) -> str:
    """按品类拼一段可直接展示的中文理由。"""
    category = facts["category"]
    if facts.get("empty"):
        return f"【{category}】暂无供应商上架该品类。"
    winner, runner_up, required = facts["winner"], facts["runner_up"], facts["required"]

    def excluded_sentence(entry: dict) -> str:
        detail = entry.get("gap") or f"需求要求 {required}，其规格为 {entry['specs']}"
        return f"{entry['name']}（{entry['id']}）{detail}，已排除。"

    if not winner:
        return f"【{category}】没有符合要求（{required}）的供应商。" + "".join(
            excluded_sentence(entry) for entry in facts["excluded"]
        )

    parts = [
        f"【{category}】推荐 {winner['name']}（{winner['id']}）：单价 {_money(winner['price'])} 元，"
        f"交期 {winner['leadTime']} 天，起订量 {winner['moq']}。"
    ]
    if any("偏长" in reason for reason in winner["reasons"]):
        parts.append("注意：该供应商交期可能赶不上需求截止日。")
    if any("不满足" in reason for reason in winner["reasons"]):
        parts.append("注意：需求数量低于其起订量。")
    if runner_up:
        price_delta = float(runner_up["price"]) - float(winner["price"])
        lead_delta = int(runner_up["leadTime"]) - int(winner["leadTime"])
        bits = []
        if price_delta > 0:
            bits.append(f"便宜 {_money(price_delta)} 元")
        elif price_delta < 0:
            bits.append(f"贵 {_money(-price_delta)} 元")
        if lead_delta > 0:
            bits.append(f"交期短 {lead_delta} 天")
        elif lead_delta < 0:
            bits.append(f"交期长 {-lead_delta} 天")
        head = f"与同样兼容的 {runner_up['name']} 相比，"
        if winner.get("tie"):
            parts.append(head + "综合得分相同，按单价升序取在前者。")
        elif bits:
            parts.append(head + "、".join(bits) + f"，综合得分更高（{winner['score']} 对 {runner_up['score']}）。")
        else:
            parts.append(f"与 {runner_up['name']} 条件接近，综合得分更高（{winner['score']} 对 {runner_up['score']}）。")
    parts.extend(excluded_sentence(entry) for entry in facts["excluded"])
    return "".join(parts)


_NUM = re.compile(r"\d+(?:\.\d+)?")

LLM_PROMPT = """你是采购助手。把下面的【事实】改写成一段通顺自然的中文推荐理由，面向采购方。
要求：
1. 只能使用【事实】里出现的数字和名称，不得新增、修改或估算任何数字。
2. 保留：推荐谁、关键数据、与备选的对比、被排除的原因。
3. 不超过 120 个字，不要标题或序号，不要夸张。
4. 只输出改写后的一段话。

【事实】
{facts_text}
"""


def _polish(base: str, llm: Callable[[str], str]) -> str:
    out = (llm(LLM_PROMPT.format(facts_text=base)) or "").strip()
    if not out or len(out) > 240:
        return base
    if not set(_NUM.findall(out)).issubset(set(_NUM.findall(base))):
        return base
    return out


def explain_match(demand: dict, result: dict, llm: Optional[Callable[[str], str]] = None) -> dict:
    """返回 ``{"byCategory": {品类: {"text", "source"}}, "summary": str}``。

    ``source`` 为 ``template`` 或 ``llm``，前端可据此标注文案来源。
    """
    components = demand.get("components") or {}
    by_category: dict[str, dict] = {}
    for category, ranked in (result.get("matches_by_category") or {}).items():
        facts = _facts(category, ranked, components.get(category, ""))
        base = template_text(facts)
        text, source = base, "template"
        if llm is not None and facts.get("winner"):
            try:
                polished = _polish(base, llm)
                if polished != base:
                    text, source = polished, "llm"
            except Exception:
                pass
        by_category[category] = {"text": text, "source": source}

    total = len(result.get("matches_by_category") or {})
    recommended = len(result.get("recommendedGroup") or [])
    summary = f"共 {total} 个品类，其中 {recommended} 个已找到推荐供应商。"
    if recommended < total:
        summary += "其余品类暂无符合要求的供应商，建议放宽规格或联系更多供应商。"
    return {"byCategory": by_category, "summary": summary}


def plan_reasons(plan: dict, primary: dict) -> list[str]:
    """组合方案的理由短句，可直接作为方案卡上的标签。"""
    reasons = [
        f"货款合计 {_money(plan['totalAmount'])} 元",
        f"最慢交期 {plan['maxLeadTime']} 天",
        f"涉及 {plan['supplierCount']} 家供应商、{plan['lineCount']} 条报价",
    ]
    if plan.get("alsoSatisfies"):
        reasons.append("同时也是" + "、".join(plan["alsoSatisfies"]) + "的方案")
    multi = [
        category
        for category in plan["coveredCategories"]
        if len([line for line in plan["lines"] if line["category"] == category]) > 1
    ]
    if multi:
        reasons.append("、".join(multi) + " 按可供量拆给多家")
    for adjustment in plan.get("adjustments") or []:
        reasons.append(
            f"{adjustment['category']} 未取单品类第一名 "
            f"{'、'.join(adjustment['from'])}：{adjustment['reason']}"
            f"（改用 {'、'.join(adjustment['to'])}）"
        )
    for exception in plan.get("moqExceptions") or []:
        reasons.append(
            f"{exception['supplyId']} 起订量 {exception['moq']} 高于本次 {exception['quantity']} 件，待厂商确认"
        )
    if plan is not primary:
        if plan["savingsVsRecommended"] > 0:
            reasons.append(f"比推荐方案省 {_money(plan['savingsVsRecommended'])} 元")
        elif plan["savingsVsRecommended"] < 0:
            reasons.append(f"比推荐方案多付 {_money(-plan['savingsVsRecommended'])} 元")
        if plan["leadTimeVsRecommended"] < 0:
            reasons.append(f"最慢交期快 {-plan['leadTimeVsRecommended']} 天")
        elif plan["leadTimeVsRecommended"] > 0:
            reasons.append(f"最慢交期慢 {plan['leadTimeVsRecommended']} 天")
    if plan["missingCategories"]:
        reasons.append("未覆盖：" + "、".join(plan["missingCategories"]))
    if not plan["withinBudget"] and plan["budgetGap"]:
        reasons.append(f"超预算 {_money(plan['budgetGap'])} 元")
    for conflict in plan.get("compatibilityConflicts") or []:
        reasons.append("组合冲突：" + conflict["message"])
    return reasons


def open_questions(
    demand: dict,
    result: dict,
    *,
    unmet: Optional[list] = None,
    plans: Optional[list] = None,
    now: Optional[datetime] = None,
) -> list[str]:
    """需要向需求方或厂商确认的事项；未知条件只追问，不替对方假设。"""
    questions: list[str] = []
    components = demand.get("components") or {}
    if not components:
        questions.append("请至少给出一个品类及规格要求，否则无法进行兼容性判断。")

    deadline = str(demand.get("deadline") or "").strip()
    if not deadline:
        questions.append("未填交期截止日，交期维度按 30 天兜底，请确认样机与量产的目标日期。")
    else:
        days = days_until(deadline, now)
        if days < 0:
            questions.append(f"交期截止日 {deadline} 已过期，当前所有候选的交期判定均不满足，请更新日期。")
        elif days == 0:
            questions.append(f"交期截止日 {deadline} 就是今天，请确认是否可延期。")

    budget = float(demand.get("budget", 0) or 0)
    primary = (plans or [None])[0]
    if not budget:
        questions.append("未填预算，利润维度按占比 1 计算，请补充预算及币种口径。")
    elif primary and primary.get("budgetGap"):
        questions.append(
            f"预算 {_money(budget)} 元低于推荐组合货款 {_money(primary['totalAmount'])} 元"
            f"（差 {_money(primary['budgetGap'])} 元），请确认预算是整批还是单台口径，或是否放宽。"
        )

    for item in unmet or []:
        questions.append(
            f"品类「{item['category']}」要求 {item['required']}：{item['reason']}，"
            "请确认是否放宽规格、更换型号或补录厂商。"
        )

    if primary:
        for shortfall in primary.get("shortfalls") or []:
            questions.append(
                f"「{shortfall['category']}」可供量不足，还缺 {shortfall['shortfall']} 件"
                f"（需 {shortfall['required']} 件），请确认排产或追加供应商。"
            )
        for line in primary.get("lines") or []:
            if line["stock"] <= 0:
                questions.append(f"{line['supplyId']}（{line['category']}）未标注可供量，请向厂商确认产能与排期。")
            if line["moq"] > line["quantity"]:
                questions.append(
                    f"{line['supplyId']} 起订量 {line['moq']} 高于本行数量 {line['quantity']}，请确认是否接单。"
                )
        for item in primary.get("unverified") or []:
            questions.append(item["question"] + f"（{'、'.join(str(x) for x in item['supplyIds'])}）。")
        for conflict in primary.get("compatibilityConflicts") or []:
            questions.append(conflict["message"] + "，请更换其中一方后再询价。")

    return list(dict.fromkeys(questions))
