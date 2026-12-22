import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import Order, OrderConfirmation


def confirmation(session: Session, user_id: uuid.UUID, code_hash: str) -> OrderConfirmation | None:
    return session.scalar(
        select(OrderConfirmation)
        .where(OrderConfirmation.code_hash == code_hash, OrderConfirmation.user_id == user_id)
        .execution_options(populate_existing=True)
    )


def for_confirmation(session: Session, confirmation_id: uuid.UUID) -> Order | None:
    return session.scalar(select(Order).where(Order.confirmation_id == confirmation_id))


def get(session: Session, user_id: uuid.UUID, order_id: uuid.UUID) -> Order | None:
    return session.scalar(
        select(Order)
        .where(Order.id == order_id, Order.user_id == user_id)
        .options(selectinload(Order.items), selectinload(Order.events))
    )


def lock(session: Session, user_id: uuid.UUID, order_id: uuid.UUID) -> Order | None:
    return session.scalar(
        select(Order).where(Order.id == order_id, Order.user_id == user_id).with_for_update()
    )


def history(session: Session, user_id: uuid.UUID, limit: int, offset: int) -> list[Order]:
    return list(
        session.scalars(
            select(Order)
            .where(Order.user_id == user_id)
            .options(selectinload(Order.items), selectinload(Order.events))
            .order_by(Order.placed_at.desc(), Order.id)
            .limit(limit)
            .offset(offset)
        )
    )


def lock_due(session: Session, now: datetime, limit: int) -> list[Order]:
    """Several workers may run at once: each skips the rows another has already claimed."""
    return list(
        session.scalars(
            select(Order)
            .where(Order.next_transition_at <= now)
            .order_by(Order.next_transition_at)
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
    )
