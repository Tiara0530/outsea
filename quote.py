"""逐行报价复算与方案比较（成员3 · AI 匹配引擎）。

企业最终可能不采用推荐组合（例如 CPU 自行拆成 i7 × 60 + i9 × 40），所以引擎除了推荐
之外还要能对任意分配做复算，保证页面显示、意向单快照与人工核算三者一致：

```python
quote = price_allocation(SUPPLIES, {"S003": 60, "S008": 40}, demand=demand)
quote["totalAmount"]            # 38400.0
quote["issues"]                 # 起订量、可供量、与需求量不符等问题
```

只按同一币种、同一交付口径的站内单价合计；缺价的供给不计作 0 元，而是列入
``issues`` 并从合计中排除（接口规范 §2.2 的 ``price`` 为单价）。
"""

from __future__ import annotations

__all__ = ["price_allocation", "compare_allocations"]


def _int(value, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def price_allocation(supplies, allocation: dict, *, demand: dict | None = None) -> dict:
    """按 ``{supplyId: 数量}`` 复算金额，并检查起订量、可供量与需求总量。"""
    index = {str(item.get("id")): item for item in supplies or []}
    lines: list[dict] = []
    issues: list[str] = []
    by_category: dict[str, float] = {}

    for supply_id, quantity in allocation.items():
        supply = index.get(str(supply_id))
        quantity = _int(quantity)
        if supply is None:
            issues.append(f"{supply_id} 不在当前供给目录中，未计入合计")
            continue
        if quantity <= 0:
            issues.append(f"{supply_id} 数量必须为正整数，未计入合计")
            continue
        if supply.get("price") in (None, ""):
            issues.append(f"{supply_id} 尚无单价（待询价），未计入合计")
            continue
        if str(supply.get("status", "active")) != "active":
            issues.append(f"{supply_id} 已下架，请重新匹配后再确认")

        price = float(supply.get("price", 0) or 0)
        category = str(supply.get("category", ""))
        subtotal = round(price * quantity, 2)
        lines.append(
            {
                "supplyId": supply.get("id"),
                "supplierId": supply.get("supplierId"),
                "category": category,
                "specs": supply.get("specs", ""),
                "unitPrice": price,
                "quantity": quantity,
                "subtotal": subtotal,
                "leadTime": _int(supply.get("leadTime", 30), 30),
            }
        )
        by_category[category] = round(by_category.get(category, 0.0) + subtotal, 2)

        moq, stock = _int(supply.get("moq", 0)), _int(supply.get("stock", 0))
        if moq > quantity:
            issues.append(f"{supply_id} 起订量 {moq} 高于本行 {quantity} 件，需厂商确认")
        if 0 < stock < quantity:
            issues.append(f"{supply_id} 可供 {stock} 件少于本行 {quantity} 件，需拆单或确认排产")
        if stock <= 0:
            issues.append(f"{supply_id} 未标注可供量，需向厂商确认产能")

    if demand is not None:
        required = max(_int(demand.get("quantity", 1), 1), 1)
        for category, total_quantity in _quantities_by_category(lines).items():
            if total_quantity != required:
                issues.append(
                    f"「{category}」分配 {total_quantity} 件与需求量 {required} 件不符，建单会被拒绝"
                )

    return {
        "lines": lines,
        "byCategory": by_category,
        "totalAmount": round(sum(line["subtotal"] for line in lines), 2),
        "maxLeadTime": max((line["leadTime"] for line in lines), default=0),
        "supplierCount": len({line["supplierId"] for line in lines}),
        "quantities": {line["supplyId"]: line["quantity"] for line in lines},
        "unitPrices": {line["supplyId"]: line["unitPrice"] for line in lines},
        "issues": list(dict.fromkeys(issues)),
    }


def _quantities_by_category(lines) -> dict:
    totals: dict[str, int] = {}
    for line in lines:
        totals[line["category"]] = totals.get(line["category"], 0) + line["quantity"]
    return totals


def compare_allocations(supplies, plan_a: dict, plan_b: dict, *, demand: dict | None = None) -> dict:
    """比较两套分配（对应前端「方案 A / 方案 B」）：总价差、交期差与变化的行。"""
    quote_a = price_allocation(supplies, plan_a, demand=demand)
    quote_b = price_allocation(supplies, plan_b, demand=demand)
    index = {str(item.get("id")): item for item in supplies or []}
    changed = []
    for supply_id in dict.fromkeys(list(plan_a) + list(plan_b)):
        before, after = _int(plan_a.get(supply_id, 0)), _int(plan_b.get(supply_id, 0))
        if before == after:
            continue
        supply = index.get(str(supply_id)) or {}
        changed.append(
            {
                "supplyId": supply_id,
                "category": supply.get("category"),
                "from": before,
                "to": after,
                "unitPrice": float(supply.get("price", 0) or 0),
                "leadTime": _int(supply.get("leadTime", 30), 30),
                "subtotalDelta": round(float(supply.get("price", 0) or 0) * (after - before), 2),
            }
        )
    return {
        "a": quote_a,
        "b": quote_b,
        "totalDelta": round(quote_b["totalAmount"] - quote_a["totalAmount"], 2),
        # 整单交期按最慢件计；逐行交期变化看 changedLines（转量的那几件可能变慢）
        "leadTimeDelta": quote_b["maxLeadTime"] - quote_a["maxLeadTime"],
        "changedLines": changed,
    }
