import uuid
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.domain.enums import MessageRole
from app.models import Conversation, Message


def get(session: Session, user_id: uuid.UUID, conversation_id: uuid.UUID) -> Conversation | None:
    return session.scalar(
        select(Conversation).where(
            Conversation.id == conversation_id, Conversation.user_id == user_id
        )
    )


def recent(session: Session, user_id: uuid.UUID, limit: int) -> list[tuple[Conversation, str]]:
    """The latest conversations, each with its first message."""
    opening = (
        select(Message.content)
        .where(Message.conversation_id == Conversation.id)
        .order_by(Message.id)
        .limit(1)
        .scalar_subquery()
    )
    found = session.execute(
        select(Conversation, opening)
        .where(Conversation.user_id == user_id)
        .order_by(Conversation.updated_at.desc())
        .limit(limit)
    )
    return [(conversation, text or "") for conversation, text in found]


def messages(session: Session, conversation_id: uuid.UUID, limit: int) -> list[Message]:
    """The newest `limit` messages, oldest first."""
    newest = session.scalars(
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.id.desc())
        .limit(limit)
    )
    return list(newest)[::-1]


def add_message(
    session: Session,
    conversation_id: uuid.UUID,
    role: MessageRole,
    content: str,
    tool_calls: list[dict[str, Any]] | None = None,
    usage: dict[str, Any] | None = None,
) -> Message:
    message = Message(
        conversation_id=conversation_id,
        role=role,
        content=content,
        tool_calls=tool_calls or [],
        usage=usage,
    )
    session.add(message)
    session.flush()
    return message


def remove(session: Session, user_id: uuid.UUID, conversation_id: uuid.UUID) -> bool:
    found = session.execute(
        delete(Conversation)
        .where(Conversation.id == conversation_id, Conversation.user_id == user_id)
        .returning(Conversation.id)
    )
    return found.first() is not None
