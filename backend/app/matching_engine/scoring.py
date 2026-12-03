"""三维打分（成员3 · AI 匹配引擎）。

公式与接口规范 §5 / ``backend/app/engine.py`` 完全一致：

```text
cost_raw   = price × quantity
profit_raw = cost_raw / (budget or 1)
efficiency = ((lead_ok ? 1 : 0) + (moq_ok ? 1 : 0)) / 2
score      = 0.45 × cost_n + 0.20 × profit_n + 0.35 × efficiency
```

``cost_n`` / ``profit_n`` 在同品类的兼容候选内做 min-max 翻转归一化；只有一个候选
或取值相同时退化为 1.0（此时分数没有区分度，理由里会说明）。

与引擎原版的唯一差别：``now`` 可注入，便于测试与复现（原版固定读 ``datetime.now()``）。
"""

from __future__ import annotations

from datetime import datetime

__all__ = [
    "WEIGHTS",
    "days_until",
    "normalize_higher_is_better",
    "raw_metrics",
    "weighted_score",
]

WEIGHTS = {"cost": 0.45, "profit": 0.20, "efficiency": 0.35}


def days_until(date_str, now: datetime | None = None) -> int:
    """距截止日剩余天数；缺失或非法日期按 30 天兜底（与原版一致）。"""
    try:
        return (datetime.fromisoformat(str(date_str)) - (now or datetime.now())).days
    except Exception:
        return 30


def normalize_higher_is_better(values) -> list[float]:
    """值越小越好 → 归一化为越高越好；全部相同时退化为 1.0。"""
    values = list(values)
    low, high = min(values), max(values)
    if high == low:
        return [1.0 for _ in values]
    return [round((high - value) / (high - low), 4) for value in values]


def _int(value, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _float(value, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def raw_metrics(demand: dict, supply: dict, *, now: datetime | None = None) -> dict:
    """单条供给的原始指标：总成本、预算占比、效率，以及交期/起订量/库存判定。"""
    quantity = _int(demand.get("quantity", 1), 1)
    price = _float(supply.get("price", 0))
    budget = _float(demand.get("budget", 0)) or 1.0
    lead_time = _int(supply.get("leadTime", 30), 30)
    moq = _int(supply.get("moq", 0))
    stock = _int(supply.get("stock", 0))
    days = days_until(demand.get("deadline", ""), now)

    lead_ok = lead_time <= max(days, 0)
    moq_ok = moq <= quantity
    cost_raw = price * quantity
    return {
        "cost_raw": cost_raw,
        "profit_raw": cost_raw / budget,
        "efficiency": ((1.0 if lead_ok else 0.0) + (1.0 if moq_ok else 0.0)) / 2.0,
        "lead_ok": lead_ok,
        "moq_ok": moq_ok,
        "stock_ok": stock >= quantity,
        "lead_time": lead_time,
        "moq": moq,
        "stock": stock,
        "price": price,
        "quantity": quantity,
        "days_to_deadline": days,
    }


def weighted_score(dimensions: dict) -> float:
    """按权重求和，保留 3 位小数；``compatibility`` 是硬门槛，不参与加权。"""
    return round(sum(WEIGHTS[key] * float(dimensions[key]) for key in WEIGHTS), 3)
