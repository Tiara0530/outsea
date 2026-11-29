"""私信：会话列表（含未读数）、消息增量拉取、发送、已读。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..deps import get_current_user, get_db
from ..envelope import APIError, ok
from ..models import (
    Conversation,
    ConversationRead,
    Message,
    User,
    new_id,
    utcnow,
)
from ..schemas import MessageCreate
from ..serializers import conversation_out, message_out

router = APIRouter(prefix="/conversations", tags=["conversations"])


def _get_conversation(db: Session, user: User, conversation_id: str) -> Conversation:
    conversation = db.get(Conversation, conversation_id)
    if conversation is None:
        raise APIError(40401, "conversation not found")
    if user.id not in (conversation.buyer_id, conversation.supplier_id):
        raise APIError(40301, "forbidden: not a participant of this conversation")
    return conversation


def _last_seq(db: Session, conversation_id: str) -> int:
    return int(
        db.scalar(
            select(func.max(Message.seq)).where(Message.conversation_id == conversation_id)
        )
        or 0
    )


def _unread_count(db: Session, conversation: Conversation, user: User) -> int:
    read = db.get(ConversationRead, (conversation.id, user.id))
    last_read = read.last_read_seq if read else 0
    return int(
        db.scalar(
            select(func.count())
            .select_from(Message)
            .where(
                Message.conversation_id == conversation.id,
                Message.seq > last_read,
                Message.sender_id != user.id,
            )
        )
        or 0
    )


def _last_message(db: Session, conversation_id: str) -> Message | None:
    return db.scalar(
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.seq.desc())
        .limit(1)
    )


@router.get("")
def list_conversations(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if user.role == "buyer":
        stmt = select(Conversation).where(Conversation.buyer_id == user.id)
    else:
        stmt = select(Conversation).where(Conversation.supplier_id == user.id)
    conversations = db.scalars(stmt.order_by(Conversation.updated_at.desc())).all()
    return ok(
        [
            conversation_out(
                conversation,
                _unread_count(db, conversation, user),
                _last_message(db, conversation.id),
            )
            for conversation in conversations
        ]
    )


@router.get("/{conversation_id}/messages")
def list_messages(
    conversation_id: str,
    after: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    conversation = _get_conversation(db, user, conversation_id)
    stmt = select(Message).where(Message.conversation_id == conversation.id)
    if after:
        stmt = stmt.where(Message.seq > after)
    messages = db.scalars(stmt.order_by(Message.seq).limit(limit)).all()
    next_after = messages[-1].seq if messages else after
    return ok(
        {
            "messages": [message_out(message) for message in messages],
            "nextAfter": next_after,
        }
    )


@router.post("/{conversation_id}/messages")
def send_message(
    conversation_id: str,
    payload: MessageCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    conversation = _get_conversation(db, user, conversation_id)
    message = Message(
        id=new_id("M"),
        conversation_id=conversation.id,
        seq=_last_seq(db, conversation.id) + 1,
        sender_id=user.id,
        text=payload.text,
    )
    conversation.updated_at = utcnow()
    db.add(message)
    db.commit()
    db.refresh(message)
    return ok(message_out(message))


@router.post("/{conversation_id}/read")
def mark_read(
    conversation_id: str,
    through: int | None = Query(default=None, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    conversation = _get_conversation(db, user, conversation_id)
    latest = _last_seq(db, conversation.id)
    target = latest if through is None else min(through, latest)
    key = (conversation.id, user.id)

    if db.get(ConversationRead, key) is None:
        db.add(ConversationRead(conversation_id=conversation.id, user_id=user.id, last_read_seq=target))
        try:
            db.flush()
        except IntegrityError:
            # Another tab may have created the first receipt concurrently.
            db.rollback()
            if db.get(ConversationRead, key) is None:
                raise

    db.execute(
        update(ConversationRead)
        .where(
            ConversationRead.conversation_id == conversation.id,
            ConversationRead.user_id == user.id,
            ConversationRead.last_read_seq < target,
        )
        .values(last_read_seq=target)
    )
    db.commit()
    read = db.get(ConversationRead, key)
    return ok(
        {
            "conversationId": conversation.id,
            "lastReadSeq": read.last_read_seq,
            "unreadCount": _unread_count(db, conversation, user),
        }
    )
