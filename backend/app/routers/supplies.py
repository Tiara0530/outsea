"""供给：上架 / 列表 / 详情 / 修改 / 下架（软删除）。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..deps import get_current_user, get_db, require_supplier
from ..envelope import APIError, ok
from ..models import Supply, User, new_id
from ..schemas import SupplyCreate, SupplyUpdate
from ..serializers import supply_out

router = APIRouter(prefix="/supplies", tags=["supplies"])


@router.get("")
def list_supplies(
    mine: bool = Query(default=False),
    category: str | None = Query(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """匹配池对登录用户可见；mine=1 只看自己的在架供给。"""
    stmt = select(Supply).where(Supply.status == "active")
    if mine:
        stmt = stmt.where(Supply.supplier_id == user.id)
    if category:
        stmt = stmt.where(Supply.category == category)
    rows = db.scalars(stmt.order_by(Supply.category, Supply.price)).all()
    return ok([supply_out(row) for row in rows])


@router.get("/{supply_id}")
def get_supply(
    supply_id: str,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    supply = db.get(Supply, supply_id)
    if supply is None:
        raise APIError(40401, "supply not found")
    return ok(supply_out(supply))


@router.post("")
def create_supply(
    payload: SupplyCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    require_supplier(user)
    supply = Supply(
        id=new_id("S"),
        supplier_id=user.id,
        category=payload.category,
        specs=payload.specs,
        origin=payload.origin,
        price=payload.price,
        moq=payload.moq,
        stock=payload.stock,
        lead_time=payload.lead_time,
        attributes=payload.attributes,
    )
    db.add(supply)
    db.commit()
    db.refresh(supply)
    return ok(supply_out(supply))


def _owned_supply(db: Session, user: User, supply_id: str) -> Supply:
    supply = db.get(Supply, supply_id)
    if supply is None:
        raise APIError(40401, "supply not found")
    if supply.supplier_id != user.id:
        raise APIError(40301, "forbidden: only the owner can manage this supply")
    return supply


@router.put("/{supply_id}")
def update_supply(
    supply_id: str,
    payload: SupplyUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    supply = _owned_supply(db, user, supply_id)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(supply, field, value)
    db.commit()
    db.refresh(supply)
    return ok(supply_out(supply))


@router.delete("/{supply_id}")
def delete_supply(
    supply_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    supply = _owned_supply(db, user, supply_id)
    supply.status = "inactive"
    db.commit()
    db.refresh(supply)
    return ok(supply_out(supply))
