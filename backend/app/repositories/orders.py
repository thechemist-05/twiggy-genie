import uuid
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.domain.enums import OrderStatus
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


def due_ids(session: Session, now: datetime, limit: int) -> list[uuid.UUID]:
    return list(
        session.scalars(
            select(Order.id)
            .where(Order.next_transition_at <= now)
            .order_by(Order.next_transition_at, Order.id)
            .limit(limit)
        )
    )


def lock_if_due(session: Session, order_id: uuid.UUID, now: datetime) -> Order | None:
    """Several workers may run at once: each skips an order that another has claimed or moved."""
    return session.scalar(
        select(Order)
        .where(Order.id == order_id, Order.next_transition_at <= now)
        .with_for_update(skip_locked=True)
        .execution_options(populate_existing=True)
    )


def scheduled_counts(
    session: Session, restaurant_id: str, since: datetime, leave_out: uuid.UUID | None
) -> dict[datetime, int]:
    """How many pre-orders a restaurant has for each delivery time from `since` on."""
    statement = (
        select(Order.scheduled_for, func.count())
        .where(
            Order.restaurant_id == restaurant_id,
            Order.scheduled_for >= since,
            Order.status != OrderStatus.CANCELLED,
        )
        .group_by(Order.scheduled_for)
    )
    if leave_out:
        statement = statement.where(Order.id != leave_out)
    return {at: count for at, count in session.execute(statement) if at is not None}


def hold_slot(session: Session, restaurant_id: str, at: datetime) -> None:
    """Until the transaction ends, nobody else can take a place at this time."""
    key = f"slot:{restaurant_id}:{int(at.timestamp())}"
    session.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(key, 0))))


def for_kitchen(session: Session, restaurant_id: str) -> list[Order]:
    """Every unfinished order, in the order that cooking has to start."""
    return list(
        session.scalars(
            select(Order)
            .where(Order.restaurant_id == restaurant_id, Order.next_transition_at.is_not(None))
            .options(selectinload(Order.items))
            .order_by(Order.starts_at, Order.id)
        )
    )
