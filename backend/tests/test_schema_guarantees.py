"""Rules the database enforces by itself, whatever the application code does."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.domain.enums import CartStatus, ConfirmationStage, OrderStatus, UserKind
from app.models import (
    Address,
    Base,
    Cart,
    CartItem,
    Order,
    OrderConfirmation,
    OrderStatusEvent,
    User,
)


def refuses(session: Session, constraint: str, *rows: Base) -> None:
    with pytest.raises(IntegrityError, match=constraint), session.begin_nested():
        session.add_all(rows)
        session.flush()


def make_user(session: Session) -> User:
    user = User(kind=UserKind.EVALUATION)
    session.add(user)
    session.flush()
    return user


def make_cart(session: Session, user: User, restaurant_id: str | None = "R001") -> Cart:
    cart = Cart(user_id=user.id, restaurant_id=restaurant_id)
    session.add(cart)
    session.flush()
    return cart


def make_address(session: Session, user: User) -> Address:
    address = Address(user_id=user.id, line1="MG Road", city="Bengaluru", lat=12.97, lng=77.59)
    session.add(address)
    session.flush()
    return address


def confirmation(user: User, cart: Cart, address: Address) -> OrderConfirmation:
    return OrderConfirmation(
        code_hash=uuid.uuid4().hex * 2, user_id=user.id, cart_id=cart.id, address_id=address.id,
        stage=ConfirmationStage.STANDARD, cart_version=1, cart_fingerprint="f" * 64, snapshot={},
        total=343, expires_at=datetime.now(UTC) + timedelta(minutes=10),
    )  # fmt: skip


def order(user: User, confirmation_id: uuid.UUID | None) -> Order:
    return Order(
        user_id=user.id, restaurant_id="R001", confirmation_id=confirmation_id,
        delivery_address={}, subtotal=343, total=343, prep_minutes=10, eta_minutes=30,
        starts_at=datetime.now(UTC),
    )  # fmt: skip


def test_registered_user_needs_credentials(session: Session) -> None:
    refuses(session, "registered_has_credentials", User(kind=UserKind.REGISTERED))


def test_one_active_cart_per_user(session: Session) -> None:
    user = make_user(session)
    make_cart(session, user).status = CartStatus.ORDERED
    make_cart(session, user)
    refuses(session, "one_active_per_user", Cart(user_id=user.id))


def test_cart_cannot_mix_restaurants(session: Session) -> None:
    cart = make_cart(session, make_user(session), "R001")
    session.add(CartItem(cart_id=cart.id, restaurant_id="R001", dish_id="D0001", quantity=1))
    session.flush()
    # D0026 belongs to R002. Neither naming R002 nor pretending it is from R001 gets it in.
    refuses(
        session,
        "fk_cart_items_cart_id",
        CartItem(cart_id=cart.id, restaurant_id="R002", dish_id="D0026", quantity=1),
    )
    refuses(
        session,
        "fk_cart_items_dish_id",
        CartItem(cart_id=cart.id, restaurant_id="R001", dish_id="D0026", quantity=1),
    )


@pytest.mark.parametrize("quantity", [0, -1, 51])
def test_quantity_limits(session: Session, quantity: int) -> None:
    cart = make_cart(session, make_user(session))
    refuses(
        session,
        "quantity_range",
        CartItem(cart_id=cart.id, restaurant_id="R001", dish_id="D0001", quantity=quantity),
    )


def test_confirmation_must_match_cart_and_address_owner(session: Session) -> None:
    owner, other = make_user(session), make_user(session)
    cart = make_cart(session, owner)
    mine, theirs = make_address(session, owner), make_address(session, other)
    refuses(session, "fk_order_confirmations_cart_id", confirmation(other, cart, theirs))
    refuses(session, "fk_order_confirmations_address_id", confirmation(owner, cart, theirs))
    session.add(confirmation(owner, cart, mine))
    session.flush()


def test_order_requires_its_own_unused_confirmation(session: Session) -> None:
    owner, other = make_user(session), make_user(session)
    issued = confirmation(owner, make_cart(session, owner), make_address(session, owner))
    session.add(issued)
    session.flush()

    refuses(session, "confirmation_id", order(owner, None))
    refuses(session, "fk_orders_confirmation_id", order(owner, uuid.uuid4()))
    refuses(session, "fk_orders_confirmation_id", order(other, issued.id))
    session.add(order(owner, issued.id))
    session.flush()
    refuses(session, "uq_orders_confirmation_id", order(owner, issued.id))


def test_order_status_is_recorded_once(session: Session) -> None:
    owner = make_user(session)
    issued = confirmation(owner, make_cart(session, owner), make_address(session, owner))
    session.add(issued)
    session.flush()
    placed = order(owner, issued.id)
    session.add(placed)
    session.flush()
    session.add(OrderStatusEvent(order_id=placed.id, status=OrderStatus.PLACED))
    session.flush()
    refuses(
        session,
        "uq_order_status_events",
        OrderStatusEvent(order_id=placed.id, status=OrderStatus.PLACED),
    )


def test_a_scheduled_order_has_a_delivery_time(session: Session) -> None:
    owner = make_user(session)
    issued = confirmation(owner, make_cart(session, owner), make_address(session, owner))
    session.add(issued)
    session.flush()
    waiting = order(owner, issued.id)
    waiting.status = OrderStatus.SCHEDULED
    refuses(session, "scheduled_has_a_time", waiting)
