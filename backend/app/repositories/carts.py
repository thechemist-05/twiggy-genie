import uuid
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, selectinload

from app.domain.enums import CartStatus
from app.models import Cart, CartItem, Dish, OrderConfirmation


def active(session: Session, user_id: uuid.UUID) -> Cart | None:
    return session.scalar(
        select(Cart).where(Cart.user_id == user_id, Cart.status == CartStatus.ACTIVE)
    )


def lock_active(session: Session, user_id: uuid.UUID) -> Cart | None:
    """Row lock held to the end of the transaction. Every cart write and every order takes it."""
    return session.scalar(
        select(Cart)
        .where(Cart.user_id == user_id, Cart.status == CartStatus.ACTIVE)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


def lock_or_create_active(session: Session, user_id: uuid.UUID) -> Cart:
    cart = lock_active(session, user_id)
    if cart is None:
        # Two first requests can race here. The partial unique index lets one insert through.
        session.execute(
            insert(Cart)
            .values(id=uuid.uuid4(), user_id=user_id, status=CartStatus.ACTIVE, version=0)
            .on_conflict_do_nothing()
        )
        cart = lock_active(session, user_id)
    if cart is None:
        raise RuntimeError("active cart missing after insert")
    return cart


def items(session: Session, cart_id: uuid.UUID) -> Sequence[tuple[CartItem, Dish]]:
    rows = session.execute(
        select(CartItem, Dish)
        .join(Dish, Dish.id == CartItem.dish_id)
        .where(CartItem.cart_id == cart_id)
        .options(selectinload(Dish.allergens))
        .order_by(CartItem.created_at, CartItem.dish_id)
        .execution_options(populate_existing=True)
    )
    return [(row[0], row[1]) for row in rows]


def invalidate_confirmations(session: Session, cart_id: uuid.UUID, now: datetime) -> None:
    session.execute(
        update(OrderConfirmation)
        .where(
            OrderConfirmation.cart_id == cart_id,
            OrderConfirmation.consumed_at.is_(None),
            OrderConfirmation.invalidated_at.is_(None),
        )
        .values(invalidated_at=now)
    )
