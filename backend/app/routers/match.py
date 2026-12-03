"""匹配推荐：纯计算不落库，仅需求所有者可看。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..deps import get_current_user, get_db
from ..envelope import APIError, ok
from ..models import Demand, Supply, User
from ..serializers import num
from ..engine import match as run_match
from ..matching_engine.engine import match as run_report

router = APIRouter(prefix="/match", tags=["match"])


def _demand_to_engine(demand: Demand) -> dict:
    return {
        "id": demand.id,
        "buyerId": demand.buyer_id,
        "product": demand.product,
        "components": dict(demand.components or {}),
        "quantity": demand.quantity,
        "deliveryAddress": demand.delivery_address,
        "budget": float(demand.budget or 0),
        "deadline": demand.deadline,
    }


def _supply_to_engine(supply: Supply) -> dict:
    return {
        "id": supply.id,
        "supplierId": supply.supplier_id,
        "category": supply.category,
        "specs": supply.specs,
        "origin": supply.origin,
        "price": float(supply.price or 0),
        "moq": supply.moq,
        "stock": supply.stock,
        "leadTime": supply.lead_time,
    }


@router.get("/{demand_id}")
def match_demand(
    demand_id: str,
    report: bool = Query(default=False),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    demand = db.get(Demand, demand_id)
    if demand is None:
        raise APIError(40401, "demand not found")
    if demand.buyer_id != user.id:
        raise APIError(40301, "forbidden: match is only visible to the demand owner")

    supplies = db.scalars(select(Supply).where(Supply.status == "active")).all()
    matcher = run_report if report else run_match
    result = matcher(
        _demand_to_engine(demand),
        [_supply_to_engine(supply) for supply in supplies],
    )
    # 价格为 Decimal -> float，避免前端 JSON 解析差异
    for items in result["matches_by_category"].values():
        for item in items:
            item["supply"]["price"] = num(item["supply"]["price"])
    return ok(result)
