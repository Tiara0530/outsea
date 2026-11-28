"""需求：发布 / 列表 / 详情 / 修改（身份一律以 token 为准）。"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..deps import get_current_user, get_db, require_buyer
from ..envelope import APIError, ok
from ..models import Connection, ConnectionItem, Demand, User, new_id
from ..schemas import DemandCreate, DemandUpdate
from ..serializers import demand_out

router = APIRouter(prefix="/demands", tags=["demands"])


def _supplier_related(db: Session, supplier_id: str) -> list[str]:
    rows = db.scalars(
        select(Connection.demand_id)
        .join(ConnectionItem, ConnectionItem.connection_id == Connection.id)
        .where(ConnectionItem.supplier_id == supplier_id)
        .distinct()
    ).all()
    return list(rows)


def _authorize_view(db: Session, user: User, demand: Demand) -> None:
    if demand.buyer_id == user.id:
        return
    if user.role == "supplier" and demand.id in _supplier_related(db, user.id):
        return
    raise APIError(40301, "forbidden: demand belongs to another buyer")


@router.get("")
def list_demands(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """买家只看自己的需求；供应商只看与自己意向单相关的需求。"""
    if user.role == "buyer":
        stmt = select(Demand).where(Demand.buyer_id == user.id)
    else:
        related = _supplier_related(db, user.id)
        if not related:
            return ok([])
        stmt = select(Demand).where(Demand.id.in_(related))
    rows = db.scalars(stmt.order_by(Demand.created_at.desc())).all()
    return ok([demand_out(row) for row in rows])


@router.get("/{demand_id}")
def get_demand(
    demand_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    demand = db.get(Demand, demand_id)
    if demand is None:
        raise APIError(40401, "demand not found")
    _authorize_view(db, user, demand)
    return ok(demand_out(demand))


@router.post("")
def create_demand(
    payload: DemandCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    require_buyer(user)
    demand_id = payload.id or new_id("D")
    if db.get(Demand, demand_id) is not None:
        raise APIError(40901, "demand id already exists")
    demand = Demand(
        id=demand_id,
        buyer_id=user.id,
        product=payload.product,
        components=payload.components,
        quantity=payload.quantity,
        delivery_address=payload.delivery_address,
        budget=payload.budget,
        deadline=payload.deadline,
    )
    db.add(demand)
    db.commit()
    db.refresh(demand)
    return ok(demand_out(demand))


@router.put("/{demand_id}")
def update_demand(
    demand_id: str,
    payload: DemandUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    demand = db.get(Demand, demand_id)
    if demand is None:
        raise APIError(40401, "demand not found")
    if demand.buyer_id != user.id:
        raise APIError(40301, "forbidden: only the owner can update this demand")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(demand, field, value)
    db.commit()
    db.refresh(demand)
    return ok(demand_out(demand))
