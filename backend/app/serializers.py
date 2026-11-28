"""ORM -> 契约 JSON 的序列化（字段名与 docs/03 一致）。"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from .models import (
    Connection,
    ConnectionItem,
    Conversation,
    Demand,
    Message,
    Supply,
    User,
)


def iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    return dt.replace(tzinfo=timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def num(value: Decimal | float | int | None) -> float | int | None:
    if value is None:
        return None
    number = float(value)
    return int(number) if number.is_integer() else round(number, 2)


def user_out(user: User) -> dict:
    return {
        "id": user.id,
        "account": user.account,
        "name": user.name,
        "role": user.role,
        "detail": user.detail,
    }


def demand_out(demand: Demand) -> dict:
    return {
        "id": demand.id,
        "buyerId": demand.buyer_id,
        "product": demand.product,
        "components": dict(demand.components or {}),
        "quantity": demand.quantity,
        "deliveryAddress": demand.delivery_address,
        "budget": num(demand.budget),
        "deadline": demand.deadline,
    }


def supply_out(supply: Supply) -> dict:
    return {
        "id": supply.id,
        "supplierId": supply.supplier_id,
        "category": supply.category,
        "specs": supply.specs,
        "origin": supply.origin,
        "price": num(supply.price),
        "moq": supply.moq,
        "stock": supply.stock,
        "leadTime": supply.lead_time,
        "status": supply.status,
    }


def item_out(item: ConnectionItem) -> dict:
    return {
        "supplyId": item.supply_id,
        "supplierId": item.supplier_id,
        "category": item.category,
        "specs": item.specs,
        "unitPrice": num(item.unit_price),
        "quantity": item.quantity,
        "subtotal": num(item.subtotal),
    }


def connection_out(connection: Connection) -> dict:
    items = sorted(connection.items, key=lambda item: item.id or 0)
    return {
        "id": connection.id,
        "demandId": connection.demand_id,
        "buyerId": connection.buyer_id,
        "supplyIds": [item.supply_id for item in items],
        "skippedCategories": list(connection.skipped_categories or []),
        "status": connection.status,
        "totalAmount": num(connection.total_amount),
        "items": [item_out(item) for item in items],
        "createdAt": iso(connection.created_at),
        "paidAt": iso(connection.paid_at),
        "paymentMethod": connection.payment_method,
        "txnNo": connection.txn_no,
    }


def message_out(message: Message) -> dict:
    return {
        "id": message.id,
        "conversationId": message.conversation_id,
        "seq": message.seq,
        "senderId": message.sender_id,
        "text": message.text,
        "at": iso(message.created_at),
    }


def conversation_out(
    conversation: Conversation,
    unread_count: int,
    last_message: Message | None,
) -> dict:
    return {
        "id": conversation.id,
        "connectionId": conversation.connection_id,
        "demandId": conversation.demand_id,
        "buyerId": conversation.buyer_id,
        "supplierId": conversation.supplier_id,
        "categories": list(conversation.categories or []),
        "unreadCount": unread_count,
        "lastMessage": message_out(last_message) if last_message else None,
        "updatedAt": iso(conversation.updated_at),
    }
