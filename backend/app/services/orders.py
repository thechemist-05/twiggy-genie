"""Preview, placement, tracking and cancellation."""

import hashlib
import json
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy.orm import Session

from app.config import get_settings
from app.domain.enums import CartStatus, ConfirmationStage, OrderStatus
from app.domain.order_state import CANCELLABLE, due_at, ensure_transition
from app.errors import DomainError, ErrorCode
from app.models import (
    Address,
    Cart,
    CartItem,
    Dish,
    Order,
    OrderConfirmation,
    OrderItem,
    OrderStatusEvent,
    Restaurant,
)
from app.repositories import carts, catalog, orders
from app.schemas import (
    CartLine,
    Charge,
    DeliveryAddress,
    OrderLine,
    OrderPreview,
    OrderView,
    PlaceResult,
    StatusEvent,
)
from app.security import digest, new_secret
from app.services.accounts import Principal, delivery_address
from app.services.carts import (
    cart_lines,
    charges,
    check_dish,
    check_restaurant,
    eta_minutes,
    total_warnings,
)
from app.services.catalog import restaurant_view


@dataclass(frozen=True)
class Quote:
    """A cart that passed every rule at one moment, with its price and delivery time."""

    cart: Cart
    restaurant: Restaurant
    address: Address
    rows: Sequence[tuple[CartItem, Dish]]
    lines: list[CartLine]
    charges: list[Charge]
    subtotal: int
    total: int
    prep_minutes: int
    eta_minutes: int
    budget_excess: int

    def delivery(self) -> DeliveryAddress:
        return DeliveryAddress(
            address_id=self.address.id,
            label=self.address.label,
            line1=self.address.line1,
            city=self.address.city,
            location_approximate=self.address.location_approximate,
        )

    def fingerprint(self) -> str:
        """Covers everything the user agreed to: dishes, quantities, prices, charges, address."""
        agreed = {
            "items": sorted((i.dish_id, i.quantity, i.unit_price) for i in self.lines),
            "charges": [c.model_dump() for c in self.charges],
            "total": self.total,
            "address": [
                self.delivery().model_dump(mode="json"),
                self.address.lat,
                self.address.lng,
            ],
        }
        return hashlib.sha256(json.dumps(agreed, sort_keys=True).encode()).hexdigest()


def _quote(
    session: Session,
    who: Principal,
    address_id: uuid.UUID | None,
    max_total: int | None,
    now: datetime,
) -> Quote:
    """Lock the cart and apply every ordering rule. Preview and placement both go through here."""
    cart = carts.lock_active(session, who.user_id)
    rows = carts.items(session, cart.id) if cart else []
    if cart is None or cart.restaurant_id is None or not rows:
        raise DomainError(ErrorCode.CART_EMPTY, "Your cart is empty.")
    restaurant = catalog.restaurant(session, cart.restaurant_id)
    if restaurant is None:
        raise RuntimeError("cart refers to a missing restaurant")
    session.refresh(restaurant)
    for _, dish in rows:
        check_dish(dish, who)
    address = delivery_address(session, who, address_id)
    if address is None:
        raise DomainError(ErrorCode.ADDRESS_REQUIRED, "Add a delivery address first.")
    point = (address.lat, address.lng)
    check_restaurant(restaurant, point, now)

    lines, extra = cart_lines(rows), charges()
    subtotal = sum(line.line_total for line in lines)
    total = subtotal + sum(c.amount for c in extra)
    if max_total is not None and total > max_total:
        raise DomainError(
            ErrorCode.BUDGET_EXCEEDED,
            f"The total of ₹{total} is above the ₹{max_total} limit for this order.",
            total=total,
            max_total=max_total,
        )
    return Quote(
        cart=cart,
        restaurant=restaurant,
        address=address,
        rows=rows,
        lines=lines,
        charges=extra,
        subtotal=subtotal,
        total=total,
        prep_minutes=max(d.prep_minutes for _, d in rows),
        eta_minutes=eta_minutes(rows, restaurant, point),
        budget_excess=max(0, total - who.default_budget) if who.default_budget else 0,
    )


def _issue_confirmation(
    session: Session,
    who: Principal,
    quote: Quote,
    snapshot: dict[str, Any],
    now: datetime,
    parent: OrderConfirmation | None = None,
) -> tuple[str, OrderConfirmation]:
    code = new_secret("cnf")
    record = OrderConfirmation(
        code_hash=digest(code),
        user_id=who.user_id,
        cart_id=quote.cart.id,
        address_id=quote.address.id,
        stage=ConfirmationStage.HIGH_VALUE if parent else ConfirmationStage.STANDARD,
        parent_id=parent.id if parent else None,
        cart_version=quote.cart.version,
        cart_fingerprint=quote.fingerprint(),
        snapshot=snapshot,
        total=quote.total,
        created_at=now,
        expires_at=now + timedelta(minutes=get_settings().confirmation_ttl_minutes),
    )
    session.add(record)
    session.flush()
    return code, record


def preview_order(
    session: Session,
    who: Principal,
    now: datetime,
    *,
    address_id: uuid.UUID | None = None,
    max_total: int | None = None,
) -> OrderPreview:
    quote = _quote(session, who, address_id, max_total, now)
    # Only the newest preview can be confirmed.
    carts.invalidate_confirmations(session, quote.cart.id, now)
    shown = {
        "items": [line.model_dump(mode="json") for line in quote.lines],
        "total": quote.total,
        "eta_minutes": quote.eta_minutes,
        "max_total": max_total,
        "budget_excess": quote.budget_excess,
    }
    code, record = _issue_confirmation(session, who, quote, shown, now)
    return OrderPreview(
        restaurant=restaurant_view(quote.restaurant, (quote.address.lat, quote.address.lng), now),
        items=quote.lines,
        subtotal=quote.subtotal,
        charges=quote.charges,
        total=quote.total,
        delivery_address=quote.delivery(),
        eta_minutes=quote.eta_minutes,
        diet=who.diet,
        allergens_avoided=sorted(who.allergens),
        warnings=total_warnings(quote.total, who),
        needs_second_confirmation=quote.total > get_settings().high_value_threshold,
        confirmation_id=code,
        expires_at=record.expires_at,
    )


def place_order(
    session: Session, who: Principal, confirmation_id: str, now: datetime
) -> PlaceResult:
    """Turn a confirmed preview into an order. The caller's transaction covers every step."""
    # The cart lock comes first and makes simultaneous attempts queue up. The confirmation is read
    # after it, so the second attempt sees what the first one did.
    carts.lock_active(session, who.user_id)
    record = orders.confirmation(session, who.user_id, digest(confirmation_id))
    if record is None:
        # Another user's id gets this same answer, so it reveals nothing.
        raise DomainError(
            ErrorCode.CONFIRMATION_INVALID, "This confirmation id is not valid. Preview again."
        )
    if record.consumed_at is not None:
        existing = orders.for_confirmation(session, record.id)
        details = {"order_id": str(existing.id)} if existing else {}
        raise DomainError(
            ErrorCode.CONFIRMATION_USED, "This confirmation was already used.", **details
        )
    if record.invalidated_at is not None:
        raise DomainError(
            ErrorCode.CART_CHANGED, "A later change or preview replaced this one. Preview again."
        )
    if record.expires_at <= now:
        raise DomainError(
            ErrorCode.CONFIRMATION_EXPIRED, "This confirmation has expired. Preview again."
        )

    try:
        quote = _quote(session, who, record.address_id, record.snapshot["max_total"], now)
    except DomainError as exc:
        if exc.code is ErrorCode.NOT_FOUND:
            raise DomainError(
                ErrorCode.CART_CHANGED, "The delivery address was removed. Preview again."
            ) from exc
        raise
    if (
        quote.cart.id != record.cart_id
        or quote.cart.version != record.cart_version
        or quote.fingerprint() != record.cart_fingerprint
        or quote.budget_excess > record.snapshot["budget_excess"]
    ):
        raise DomainError(
            ErrorCode.CART_CHANGED, "The order no longer matches the preview. Preview again."
        )

    record.consumed_at = now
    threshold = get_settings().high_value_threshold
    if quote.total > threshold and record.stage is ConfirmationStage.STANDARD:
        code, second = _issue_confirmation(session, who, quote, record.snapshot, now, record)
        return PlaceResult(
            status="confirmation_required",
            message=(
                f"Not placed yet. The total of ₹{quote.total} is above ₹{threshold}. Ask the user "
                "to confirm this amount again, then use the new confirmation id."
            ),
            confirmation_id=code,
            expires_at=second.expires_at,
            total=quote.total,
        )
    return PlaceResult(
        status="placed",
        message="Order placed.",
        order=order_view(_create_order(session, who, quote, record, now), quote.restaurant.name),
        total=quote.total,
    )


def _next_due(order: Order) -> datetime | None:
    return due_at(
        order.status,
        placed_at=order.placed_at,
        prep_minutes=order.prep_minutes,
        eta_minutes=order.eta_minutes,
        scale=get_settings().order_time_scale,
    )


def _create_order(
    session: Session, who: Principal, quote: Quote, record: OrderConfirmation, now: datetime
) -> Order:
    order = Order(
        user_id=who.user_id,
        restaurant_id=quote.restaurant.id,
        confirmation_id=record.id,
        status=OrderStatus.PLACED,
        delivery_address=quote.delivery().model_dump(mode="json"),
        subtotal=quote.subtotal,
        charges=[c.model_dump() for c in quote.charges],
        charges_total=quote.total - quote.subtotal,
        total=quote.total,
        prep_minutes=quote.prep_minutes,
        eta_minutes=quote.eta_minutes,
        placed_at=now,
    )
    order.next_transition_at = _next_due(order)
    order.items = [
        OrderItem(
            dish_id=line.dish_id,
            dish_name=line.name,
            unit_price=line.unit_price,
            quantity=line.quantity,
        )
        for line in quote.lines
    ]
    order.events = [OrderStatusEvent(status=OrderStatus.PLACED, at=now)]
    session.add(order)
    quote.cart.status = CartStatus.ORDERED
    session.flush()
    return order


def order_view(order: Order, restaurant_name: str) -> OrderView:
    minutes = order.eta_minutes * get_settings().order_time_scale
    return OrderView(
        order_id=order.id,
        status=order.status,
        restaurant_id=order.restaurant_id,
        restaurant_name=restaurant_name,
        items=[
            OrderLine(
                dish_id=i.dish_id, name=i.dish_name, unit_price=i.unit_price, quantity=i.quantity
            )
            for i in order.items
        ],
        subtotal=order.subtotal,
        charges=[Charge.model_validate(c) for c in order.charges],
        total=order.total,
        delivery_address=DeliveryAddress.model_validate(order.delivery_address),
        placed_at=order.placed_at,
        eta_minutes=order.eta_minutes,
        estimated_delivery_at=(
            order.placed_at + timedelta(minutes=minutes) if order.next_transition_at else None
        ),
        can_cancel=order.status in CANCELLABLE,
        history=[StatusEvent(status=e.status, at=e.at) for e in order.events],
    )


def _view(session: Session, order: Order) -> OrderView:
    restaurant = catalog.restaurant(session, order.restaurant_id)
    return order_view(order, restaurant.name if restaurant else order.restaurant_id)


def track_order(session: Session, who: Principal, order_id: uuid.UUID) -> OrderView:
    order = orders.get(session, who.user_id, order_id)
    if order is None:
        raise DomainError(ErrorCode.NOT_FOUND, "You have no order with that id.")
    return _view(session, order)


def order_history(
    session: Session, who: Principal, limit: int = 20, offset: int = 0
) -> list[OrderView]:
    return [_view(session, o) for o in orders.history(session, who.user_id, limit, offset)]


def move_order(session: Session, order: Order, target: OrderStatus, now: datetime) -> None:
    ensure_transition(order.status, target)
    order.status = target
    order.next_transition_at = _next_due(order)
    session.add(OrderStatusEvent(order_id=order.id, status=target, at=now))
    session.flush()


def cancel_order(session: Session, who: Principal, order_id: uuid.UUID, now: datetime) -> OrderView:
    order = orders.lock(session, who.user_id, order_id)
    if order is None:
        raise DomainError(ErrorCode.NOT_FOUND, "You have no order with that id.")
    move_order(session, order, OrderStatus.CANCELLED, now)
    session.expire(order)
    return _view(session, order)
