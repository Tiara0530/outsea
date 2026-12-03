"""供应商组合推荐（成员3 · AI 匹配引擎）。

整机类需求要同时拿下多个部件，单品类第一名的简单拼接不一定可执行：库存不够要拆单，
最便宜的一组可能交期最慢，预算卡死时需要另一套取舍。本模块在打分结果之上给出若干
条可直接建单的组合方案。

四种意图（不可行或与首选重复的方案不会输出）：

| planId | 意图 | 选法 |
|---|---|---|
| ``best-value`` | 综合最优（默认推荐） | 每品类取综合分第一，等价于 ``recommendedGroup`` |
| ``lowest-cost`` | 货款最低 | 每品类取可执行的最低单价 |
| ``fastest`` | 交期最短 | 每品类取可执行的最短交期，整机按最慢件计 |
| ``fewest-suppliers`` | 供应商最少 | 贪心选覆盖品类最多的供应商，便于集中下单 |

约束：逐行满足起订量；库存不足时按同一意图顺序拆给下一家（``allow_split``）；库存
未标注（``<=0``）视为待确认产能，不当作 0 处理。``quantities`` / ``unitPrices`` 的
结构与 ``POST /api/v1/connections`` 的拆单入参一致，可直接提交建单。
"""

from __future__ import annotations

from .compatibility import cross_check

__all__ = ["build_plans", "PLAN_LABELS"]

PLAN_LABELS = {
    "best-value": "综合最优",
    "lowest-cost": "货款最低",
    "fastest": "交期最短",
    "fewest-suppliers": "供应商最少",
}


def _int(value, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _line(item: dict, quantity: int) -> dict:
    supply = item["supply"]
    price = float(supply.get("price", 0) or 0)
    return {
        "supplyId": supply.get("id"),
        "supplierId": supply.get("supplierId"),
        "category": supply.get("category"),
        "specs": supply.get("specs", ""),
        "unitPrice": price,
        "quantity": quantity,
        "subtotal": round(price * quantity, 2),
        "leadTime": _int(supply.get("leadTime", 30), 30),
        "moq": _int(supply.get("moq", 0)),
        "stock": _int(supply.get("stock", 0)),
        "score": item.get("score", 0.0),
    }


def _capacity(item: dict, quantity: int) -> int:
    """单条供给本次可承接的件数；库存未标注时按需求量处理，并在待询项中提示。"""
    stock = _int(item["supply"].get("stock", 0))
    return quantity if stock <= 0 else min(stock, quantity)


def _allocate(candidates: list, quantity: int, *, allow_split: bool) -> tuple[list, int]:
    """按给定顺序分配数量，返回 ``(lines, shortfall)``。

    若全部候选的起订量都高于需求量（样机、小批量常见），不丢弃该品类：保留顺序第一的
    候选作为询价草稿，把起订量差额记在 ``moqShortfall`` 上，由待询问题向厂商确认。
    """
    lines: list[dict] = []
    remaining = quantity
    for item in candidates:
        if remaining <= 0:
            break
        take = min(_capacity(item, quantity), remaining)
        if take <= 0 or _int(item["supply"].get("moq", 0)) > take:
            continue
        lines.append(_line(item, take))
        remaining -= take
        if not allow_split:
            break

    if not lines and candidates:
        line = _line(candidates[0], quantity)
        line["moqShortfall"] = _int(candidates[0]["supply"].get("moq", 0)) - quantity
        return [line], 0
    return lines, max(remaining, 0)


def _orders(pool: dict, intent: str) -> dict:
    """按意图给出每个品类的候选顺序。"""
    if intent == "lowest-cost":
        key = lambda item: (float(item["supply"].get("price", 0) or 0), _int(item["supply"].get("leadTime", 30), 30))
    elif intent == "fastest":
        key = lambda item: (_int(item["supply"].get("leadTime", 30), 30), float(item["supply"].get("price", 0) or 0))
    else:  # best-value：沿用打分排序
        return {category: list(items) for category, items in pool.items()}
    return {category: sorted(items, key=key) for category, items in pool.items()}


def _fewest_supplier_orders(pool: dict) -> dict:
    """贪心：优先使用能覆盖更多品类的供应商，其次综合分高、单价低。"""
    coverage: dict[str, set] = {}
    for category, items in pool.items():
        for item in items:
            coverage.setdefault(str(item["supply"].get("supplierId")), set()).add(category)
    return {
        category: sorted(
            items,
            key=lambda item: (
                -len(coverage.get(str(item["supply"].get("supplierId")), ())),
                -float(item.get("score", 0) or 0),
                float(item["supply"].get("price", 0) or 0),
            ),
        )
        for category, items in pool.items()
    }


def _repair_conflicts(lines: list, pool: dict, quantity: int, *, allow_split: bool, mode: str):
    """smart 模式下尝试换掉与组合冲突的部件（如接口与主板不一致的 CPU）。

    返回 ``(lines, verdict, adjustments)``；``adjustments`` 记录换了哪个品类、为什么换，
    方案理由里会说明「单品类第一名为什么没被采用」。
    """
    verdict = cross_check(lines, mode=mode)
    adjustments: list[dict] = []
    if mode != "smart" or not verdict["conflicts"]:
        return lines, verdict, adjustments

    conflicting = {sid for conflict in verdict["conflicts"] for sid in conflict["supplyIds"]}
    message = verdict["conflicts"][0]["message"]
    for category, items in pool.items():
        current = [line for line in lines if line["category"] == category]
        if not any(line["supplyId"] in conflicting for line in current):
            continue
        used = {line["supplyId"] for line in current}
        alternatives = [item for item in items if item["supply"].get("id") not in used]
        for alternative in alternatives:
            trial_lines, shortfall = _allocate([alternative] + alternatives, quantity, allow_split=allow_split)
            if shortfall or not trial_lines:
                continue
            candidate = [line for line in lines if line["category"] != category] + trial_lines
            trial = cross_check(candidate, mode=mode)
            if not trial["conflicts"]:
                adjustments.append(
                    {
                        "category": category,
                        "from": [line["supplyId"] for line in current],
                        "to": [line["supplyId"] for line in trial_lines],
                        "reason": f"{message}，已换为同品类可配套的候选",
                    }
                )
                return candidate, trial, adjustments
    return lines, verdict, adjustments


def _assemble(demand: dict, pool: dict, orders: dict, intent: str, *, allow_split: bool, mode: str) -> dict | None:
    quantity = max(_int(demand.get("quantity", 1), 1), 1)
    lines: list[dict] = []
    shortfalls: list[dict] = []
    for category in pool:
        allocated, shortfall = _allocate(orders.get(category, []), quantity, allow_split=allow_split)
        if not allocated:
            continue
        lines.extend(allocated)
        if shortfall:
            shortfalls.append({"category": category, "shortfall": shortfall, "required": quantity})
    if not lines:
        return None

    lines, verdict, adjustments = _repair_conflicts(
        lines, pool, quantity, allow_split=allow_split, mode=mode
    )
    # 报价行按需求里品类的书写顺序排列，同品类内按数量降序，便于前端逐行渲染
    order = {category: index for index, category in enumerate(pool)}
    lines.sort(key=lambda line: (order.get(line["category"], 99), -line["quantity"], line["supplyId"]))
    categories = list(dict.fromkeys(line["category"] for line in lines))
    total = round(sum(line["subtotal"] for line in lines), 2)
    budget = float(demand.get("budget", 0) or 0)
    missing = [category for category in (demand.get("components") or {}) if category not in categories]
    return {
        "planId": intent,
        "label": PLAN_LABELS.get(intent, intent),
        "intent": intent,
        "alsoSatisfies": [],
        "lines": lines,
        "quantities": {line["supplyId"]: line["quantity"] for line in lines},
        "unitPrices": {line["supplyId"]: line["unitPrice"] for line in lines},
        "supplyIds": [line["supplyId"] for line in lines],
        "coveredCategories": categories,
        "missingCategories": missing,
        "skippedCategories": missing,
        "shortfalls": shortfalls,
        "totalAmount": total,
        "unitTotal": round(total / quantity, 4) if quantity else total,
        "maxLeadTime": max((line["leadTime"] for line in lines), default=0),
        "supplierCount": len({line["supplierId"] for line in lines}),
        "lineCount": len(lines),
        "withinBudget": bool(budget) and total <= budget if budget else True,
        "budgetGap": round(total - budget, 2) if budget and total > budget else 0.0,
        "compatibilityConflicts": verdict["conflicts"],
        "unverified": verdict["unverified"],
        "adjustments": adjustments,
        "moqExceptions": [
            {
                "supplyId": line["supplyId"],
                "category": line["category"],
                "moq": line["moq"],
                "quantity": line["quantity"],
            }
            for line in lines
            if line.get("moqShortfall", 0) > 0
        ],
        "reasons": [],
    }


def _signature(plan: dict):
    return tuple(sorted((line["supplyId"], line["quantity"]) for line in plan["lines"]))


def _improves(plan: dict, primary: dict, intent: str) -> bool:
    """备选方案必须在自己的意图上真的优于推荐方案，否则不输出。"""
    if plan["missingCategories"] != primary["missingCategories"]:
        return False
    if intent == "lowest-cost":
        return plan["totalAmount"] < primary["totalAmount"] - 0.01
    if intent == "fastest":
        return plan["maxLeadTime"] < primary["maxLeadTime"]
    if intent == "fewest-suppliers":
        return plan["supplierCount"] < primary["supplierCount"]
    return True


def build_plans(demand: dict, matches_by_category: dict, *, mode: str = "strict", allow_split: bool = True) -> list:
    """生成组合方案列表，首项为默认推荐；无可用候选时返回空列表。"""
    pool = {
        category: [item for item in ranked if not item["excluded"]]
        for category, ranked in (matches_by_category or {}).items()
    }
    pool = {category: items for category, items in pool.items() if items}
    if not pool:
        return []

    builders = [
        ("best-value", _orders(pool, "best-value")),
        ("lowest-cost", _orders(pool, "lowest-cost")),
        ("fastest", _orders(pool, "fastest")),
        ("fewest-suppliers", _fewest_supplier_orders(pool)),
    ]
    plans: list[dict] = []
    seen: dict = {}
    for intent, orders in builders:
        plan = _assemble(demand, pool, orders, intent, allow_split=allow_split, mode=mode)
        if plan is None:
            continue
        signature = _signature(plan)
        if signature in seen:
            kept = seen[signature]
            if plan["label"] not in kept["alsoSatisfies"]:
                kept["alsoSatisfies"].append(plan["label"])
            continue
        if plans and not _improves(plan, plans[0], intent):
            # 该意图没有真的赢过推荐方案（例如库存不足拆单后交期没变短），不输出噪声方案
            continue
        seen[signature] = plan
        plans.append(plan)

    if not plans:
        return []

    from .reasons import plan_reasons  # 延迟导入，避免循环引用

    primary = plans[0]
    for plan in plans:
        plan["isRecommended"] = plan is primary
        plan["savingsVsRecommended"] = round(primary["totalAmount"] - plan["totalAmount"], 2)
        plan["leadTimeVsRecommended"] = plan["maxLeadTime"] - primary["maxLeadTime"]
        plan["reasons"] = plan_reasons(plan, primary)
    return plans
