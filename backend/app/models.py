"""ORM 模型：用户 / 需求 / 供给 / 意向单（含价格快照）/ 会话 / 消息。"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    JSON,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    """统一存 UTC 朴素时间，输出时补 Z。"""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def new_id(prefix: str) -> str:
    return prefix + uuid.uuid4().hex[:6]


def money(value) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"))


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    account: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(128), default="")
    role: Mapped[str] = mapped_column(String(16), index=True)  # buyer | supplier
    detail: Mapped[str] = mapped_column(String(255), default="")
    password_hash: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Demand(Base):
    __tablename__ = "demands"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    buyer_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    product: Mapped[str] = mapped_column(String(128), default="")
    components: Mapped[dict] = mapped_column(JSON, default=dict)
    quantity: Mapped[int] = mapped_column(Integer, default=1)
    delivery_address: Mapped[str] = mapped_column(String(255), default="")
    budget: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0"))
    deadline: Mapped[str] = mapped_column(String(32), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Supply(Base):
    __tablename__ = "supplies"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    supplier_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    category: Mapped[str] = mapped_column(String(64), index=True)
    specs: Mapped[str] = mapped_column(Text, default="")
    origin: Mapped[str] = mapped_column(String(128), default="")
    price: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0"))
    moq: Mapped[int] = mapped_column(Integer, default=0)
    stock: Mapped[int] = mapped_column(Integer, default=0)
    lead_time: Mapped[int] = mapped_column("leadTime", Integer, default=0)
    status: Mapped[str] = mapped_column(String(16), default="active")  # active | inactive
    attributes: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class SupplyPrice(Base):
    __tablename__ = "supply_prices"

    supply_id: Mapped[str] = mapped_column(ForeignKey("supplies.id"), primary_key=True)
    revision: Mapped[int] = mapped_column(Integer, primary_key=True)
    price: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    recorded_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Connection(Base):
    __tablename__ = "connections"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    demand_id: Mapped[str] = mapped_column(ForeignKey("demands.id"), index=True)
    buyer_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    skipped_categories: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(16), default="connected")
    total_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    payment_method: Mapped[str | None] = mapped_column(String(32), nullable=True)
    txn_no: Mapped[str | None] = mapped_column(String(64), nullable=True)

    items: Mapped[list["ConnectionItem"]] = relationship(
        back_populates="connection", cascade="all, delete-orphan", lazy="selectin"
    )
    conversations: Mapped[list["Conversation"]] = relationship(
        back_populates="connection", cascade="all, delete-orphan", lazy="selectin"
    )


class ConnectionItem(Base):
    """意向单条目：建单瞬间的价格/规格快照，供应商改价不影响历史单。"""

    __tablename__ = "connection_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    connection_id: Mapped[str] = mapped_column(ForeignKey("connections.id"), index=True)
    supply_id: Mapped[str] = mapped_column(ForeignKey("supplies.id"), index=True)
    supplier_id: Mapped[str] = mapped_column(String(64), index=True)
    category: Mapped[str] = mapped_column(String(64))
    specs: Mapped[str] = mapped_column(Text, default="")
    unit_price: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0"))
    quantity: Mapped[int] = mapped_column(Integer, default=1)
    subtotal: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0"))

    connection: Mapped[Connection] = relationship(back_populates="items")


class Conversation(Base):
    __tablename__ = "conversations"
    __table_args__ = (UniqueConstraint("connection_id", "supplier_id", name="uq_conversation"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    connection_id: Mapped[str] = mapped_column(ForeignKey("connections.id"), index=True)
    demand_id: Mapped[str] = mapped_column(ForeignKey("demands.id"), index=True)
    buyer_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    supplier_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    categories: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    connection: Mapped[Connection] = relationship(back_populates="conversations")


class ConversationRead(Base):
    __tablename__ = "conversation_reads"

    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversations.id"), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True)
    last_read_seq: Mapped[int] = mapped_column(Integer, default=0)


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (UniqueConstraint("conversation_id", "seq", name="uq_message_seq"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversations.id"), index=True)
    seq: Mapped[int] = mapped_column(Integer)
    sender_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class FactoryProject(Base):
    __tablename__ = "factory_projects"

    buyer_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True)
    project_key: Mapped[str] = mapped_column(String(36), primary_key=True)
    brief: Mapped[dict] = mapped_column(JSON)


class FactoryInquiry(Base):
    __tablename__ = "factory_inquiries"
    __table_args__ = (UniqueConstraint("buyer_id", "project_key", "capability_id"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    buyer_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    supplier_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    project_key: Mapped[str] = mapped_column(String(36))
    capability_id: Mapped[str] = mapped_column(String(64))
    capability: Mapped[dict] = mapped_column(JSON)
    brief: Mapped[dict] = mapped_column(JSON)
    quotes: Mapped[list] = mapped_column(JSON, default=list)
    revision: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class FactoryOrder(Base):
    """买家确认一版厂商报价后生成的生产意向单，金额按报价快照冻结。"""

    __tablename__ = "factory_orders"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    inquiry_id: Mapped[str] = mapped_column(ForeignKey("factory_inquiries.id"), unique=True, index=True)
    buyer_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    supplier_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    project_key: Mapped[str] = mapped_column(String(36), index=True)
    capability: Mapped[dict] = mapped_column(JSON)
    brief: Mapped[dict] = mapped_column(JSON)
    quote: Mapped[dict] = mapped_column(JSON)
    currency: Mapped[str] = mapped_column(String(8))
    total_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0"))
    status: Mapped[str] = mapped_column(String(16), default="created")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    payment_method: Mapped[str | None] = mapped_column(String(32), nullable=True)
    txn_no: Mapped[str | None] = mapped_column(String(64), nullable=True)
