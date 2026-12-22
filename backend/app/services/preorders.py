"""Pre-orders after they are placed: other delivery times, other dishes, and the hand-over to the
restaurant when it is time to cook."""

import uuid
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.config import get_settings
from app.domain.enums import OrderStatus
from app.domain.hours import spoken
from app.errors import DomainError, ErrorCode
from app.models import CartItem, Order, Restaurant
from app.repositories import carts as cart_rows
from app.repositories import catalog
from app.repositories import orders as order_rows
from app.schemas import CartView, DeliveryTimes, OrderView
from app.services import accounts, carts, orders, slots
from app.services.accounts import Principal


def _restaurant(session: Session, restaurant_id: str) -> Restaurant:
    restaurant = catalog.restaurant(session, restaurant_id)
    if restaurant is None:
        raise RuntimeError("missing restaurant")
    return restaurant


def times_for_cart(
    session: Session, who: Principal, address_id: uuid.UUID | None, now: datetime
) -> DeliveryTimes:
    """The delivery times for what is in the cart. A far address or a slow dish needs longer."""
    cart = cart_rows.active(session, who.user_id)
    rows = cart_rows.items(session, cart.id) if cart else []
    if cart is None or cart.restaurant_id is None or not rows:
        raise DomainError(ErrorCode.CART_EMPTY, "Your cart is empty.")
    address = accounts.delivery_address(session, who, address_id)
    if address is None:
        raise DomainError(ErrorCode.ADDRESS_REQUIRED, "Add a delivery address first.")
    restaurant = _restaurant(session, cart.restaurant_id)
    eta = carts.eta_minutes(rows, restaurant, (address.lat, address.lng))
    changing = carts.changing_order(session, cart)
    return slots.by_day(restaurant, now, slots.available(session, restaurant, eta, now, changing))


def times_for_order(
    session: Session, who: Principal, order_id: uuid.UUID, now: datetime
) -> DeliveryTimes:
    order = order_rows.get(session, who.user_id, order_id)
    if order is None:
        raise DomainError(ErrorCode.NOT_FOUND, "You have no order with that id.")
    _must_be_waiting(order, now)
    restaurant = _restaurant(session, order.restaurant_id)
    free = slots.available(session, restaurant, order.eta_minutes, now, order)
    return slots.by_day(restaurant, now, free)


def _must_be_waiting(order: Order, now: datetime) -> None:
    if order.scheduled_for is None:
        raise DomainError(ErrorCode.ORDER_LOCKED, "Only a pre-order can be changed.")
    if order.status is OrderStatus.CANCELLED:
        raise DomainError(ErrorCode.ORDER_LOCKED, "This pre-order was cancelled.")
    if not carts.can_change(order, now):
        raise DomainError(ErrorCode.ORDER_LOCKED, carts.LOCKED)


def reschedule(
    session: Session, who: Principal, order_id: uuid.UUID, deliver_at: datetime, now: datetime
) -> OrderView:
    order = orders.locked(session, who, order_id)
    _must_be_waiting(order, now)
    if deliver_at != order.scheduled_for:
        restaurant = _restaurant(session, order.restaurant_id)
        slots.check(
            session, restaurant, order.eta_minutes, deliver_at, now, changing=order, placing=True
        )
        orders.schedule(order, deliver_at)
        session.flush()
    return orders.view_order(session, who, order, now)


def change_dishes(
    session: Session, who: Principal, order_id: uuid.UUID, replace_cart: bool, now: datetime
) -> CartView:
    """Put a pre-order's dishes in the cart. The order stays as it is until a new preview of that
    cart is confirmed, which then changes this order instead of placing another."""
    # The cart is locked before the order, as placing does, so the two cannot block each other.
    cart = cart_rows.lock_or_create_active(session, who.user_id)
    order = orders.locked(session, who, order_id)
    _must_be_waiting(order, now)
    if cart.changing_order_id == order.id:
        return carts.view_cart(session, who, now)
    old = cart_rows.items(session, cart.id)
    if old and not replace_cart:
        raise DomainError(
            ErrorCode.CART_NOT_EMPTY, "Your cart has other dishes. Empty it to change this order."
        )
    for item, _ in old:
        session.delete(item)
    session.flush()
    cart.restaurant_id = order.restaurant_id
    cart.changing_order_id = order.id
    session.flush()
    session.add_all(
        CartItem(
            cart_id=cart.id,
            restaurant_id=order.restaurant_id,
            dish_id=line.dish_id,
            quantity=line.quantity,
            created_at=now,
        )
        for line in order.items
    )
    carts.touch(session, cart, now)
    return carts.view_cart(session, who, now)


def release(session: Session, order: Order, now: datetime) -> None:
    """Hand a waiting pre-order to its restaurant, or cancel it if that is no longer possible.

    The caller holds the order's lock, and the status changes in the same transaction, so this
    happens once however many servers are running.
    """
    if order.scheduled_for is None:
        raise RuntimeError("a scheduled order has no delivery time")
    who = accounts.customer(session, order.user_id)
    restaurant = _restaurant(session, order.restaurant_id)
    session.refresh(restaurant)
    problem = orders.release_problem(session, who, order, restaurant)
    grace = timedelta(minutes=get_settings().preorder_grace_minutes)
    if problem is None and now - order.starts_at > grace:
        problem = (
            f"We could not pass this order to {restaurant.name} in time for "
            f"{spoken(order.scheduled_for)}."
        )
    if problem:
        orders.move_order(session, order, OrderStatus.CANCELLED, now, reason=problem)
        return
    order.starts_at = max(order.starts_at, now)  # a late start makes the delivery that much later
    orders.move_order(session, order, OrderStatus.ACCEPTED, now)
