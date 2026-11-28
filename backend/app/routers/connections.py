"""意向单：建立连接（价格快照 + 幂等）、列表、详情、模拟支付。"""

from __future__ import annotations

import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..deps import get_current_user, get_db, require_buyer
from ..envelope import APIError, ok
from ..models import (
    Connection,
    ConnectionItem,
    Conversation,
    Demand,
    Supply,
    User,
    money,
    new_id,
    utcnow,
)
from ..schemas import ConnectionCreate, PayRequest
from ..serializers import connection_out

router = APIRouter(prefix="/connections", tags=["connections"])


def _supplier_connection_ids(db: Session, supplier_id: str) -> list[str]:
    rows = db.scalars(
        select(ConnectionItem.connection_id)
        .where(ConnectionItem.supplier_id == supplier_id)
        .distinct()
    ).all()
    return list(rows)


def _is_participant(connection: Connection, user: User) -> bool:
    if connection.buyer_id == user.id:
        return True
    return any(item.supplier_id == user.id for item in connection.items)


def _find_idempotent(
    db: Session, demand_id: str, supply_ids: set[str]
) -> Connection | None:
    candidates = db.scalars(
        select(Connection).where(
            Connection.demand_id == demand_id,
            Connection.status != "cancelled",
        )
    ).all()
    for candidate in candidates:
        if {item.supply_id for item in candidate.items} == supply_ids:
            return candidate
    return None


@router.get("")
def list_connections(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if user.role == "buyer":
        stmt = select(Connection).where(Connection.buyer_id == user.id)
    else:
        ids = _supplier_connection_ids(db, user.id)
        if not ids:
            return ok([])
        stmt = select(Connection).where(Connection.id.in_(ids))
    rows = db.scalars(stmt.order_by(Connection.created_at.desc())).all()
    return ok([connection_out(row) for row in rows])


@router.get("/{connection_id}")
def get_connection(
    connection_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    connection = db.get(Connection, connection_id)
    if connection is None:
        raise APIError(40401, "connection not found")
    if not _is_participant(connection, user):
        raise APIError(40301, "forbidden: not a participant of this connection")
    return ok(connection_out(connection))


@router.post("")
def create_connection(
    payload: ConnectionCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    require_buyer(user)

    demand = db.get(Demand, payload.demand_id)
    if demand is None:
        raise APIError(40401, "demand not found")
    if demand.buyer_id != user.id:
        raise APIError(40301, "forbidden: demand belongs to another buyer")

    supplies = db.scalars(
        select(Supply).where(Supply.id.in_(payload.supply_ids))
    ).all()
    by_id = {supply.id: supply for supply in supplies}
    missing = [sid for sid in payload.supply_ids if sid not in by_id]
    if missing:
        raise APIError(40401, "supplies not found: " + ",".join(missing))
    inactive = [supply.id for supply in supplies if supply.status != "active"]
    if inactive:
        raise APIError(40001, "supplies are inactive: " + ",".join(inactive))

    existing = _find_idempotent(db, demand.id, set(payload.supply_ids))
    if existing is not None:
        return ok(connection_out(existing))

    connection = Connection(
        id=new_id("C"),
        demand_id=demand.id,
        buyer_id=user.id,
        skipped_categories=list(payload.skipped_categories),
        status="connected",
        total_amount=Decimal("0"),
    )
    db.add(connection)
    db.flush()  # 先落主表，后面的条目/会话要引用它

    total = Decimal("0")
    categories_by_supplier: dict[str, list[str]] = {}
    for supply_id in payload.supply_ids:  # 保持用户勾选顺序
        supply = by_id[supply_id]
        unit_price = money(supply.price or 0)
        subtotal = money(unit_price * demand.quantity)
        total += subtotal
        db.add(
            ConnectionItem(
                connection_id=connection.id,
                supply_id=supply.id,
                supplier_id=supply.supplier_id,
                category=supply.category,
                specs=supply.specs,
                unit_price=unit_price,
                quantity=demand.quantity,
                subtotal=subtotal,
            )
        )
        categories_by_supplier.setdefault(supply.supplier_id, []).append(supply.category)

    connection.total_amount = money(total)

    for supplier_id, categories in categories_by_supplier.items():
        db.add(
            Conversation(
                id=new_id("CV"),
                connection_id=connection.id,
                demand_id=demand.id,
                buyer_id=user.id,
                supplier_id=supplier_id,
                categories=categories,
            )
        )

    db.commit()
    db.refresh(connection)
    return ok(connection_out(connection))


@router.post("/{connection_id}/pay")
def pay_connection(
    connection_id: str,
    payload: PayRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    connection = db.get(Connection, connection_id)
    if connection is None:
        raise APIError(40401, "connection not found")
    if connection.buyer_id != user.id:
        raise APIError(40301, "forbidden: only the buyer can pay this connection")
    if connection.status == "paid":
        raise APIError(40902, "connection already paid")
    if connection.status == "cancelled":
        raise APIError(40902, "connection cancelled")

    connection.status = "paid"
    connection.paid_at = utcnow()
    connection.payment_method = payload.method
    connection.txn_no = "PAY" + uuid.uuid4().hex[:10].upper()
    db.commit()
    db.refresh(connection)
    return ok(connection_out(connection))
