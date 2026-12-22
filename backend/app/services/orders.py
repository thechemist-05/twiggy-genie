"""Preview, placement, tracking and cancellation."""

import hashlib
import json
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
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
from app.services import slots
from app.services.accounts import Principal, delivery_address
from app.services.carts import (
    LOCKED,
    can_change,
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
    deliver_at: datetime | None = None  # set for a pre-order
    changing: Order | None = None  # the pre-order this cart changes, locked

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
        if self.deliver_at:
            agreed["deliver_at"] = self.deliver_at.astimezone(UTC).isoformat()
        if self.changing:
            agreed["changes"] = str(self.changing.id)
        return hashlib.sha256(json.dumps(agreed, sort_keys=True).encode()).hexdigest()


def _quote(
    session: Session,
    who: Principal,
    address_id: uuid.UUID | None,
    max_total: int | None,
    now: datetime,
    deliver_at: datetime | None = None,
    *,
    placing: bool = False,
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
    changing = None
    if cart.changing_order_id:
        changing = orders.lock(session, who.user_id, cart.changing_order_id)
        if changing is None or not can_change(changing, now):
            raise DomainError(ErrorCode.ORDER_LOCKED, LOCKED)
        deliver_at = deliver_at or changing.scheduled_for
        address_id = address_id or uuid.UUID(changing.delivery_address["address_id"])
    for _, dish in rows:
        check_dish(dish, who)
    address = delivery_address(session, who, address_id)
    if address is None:
        raise DomainError(ErrorCode.ADDRESS_REQUIRED, "Add a delivery address first.")
    point = (address.lat, address.lng)
    eta = eta_minutes(rows, restaurant, point)
    try:
        check_restaurant(restaurant, point, now, for_later=deliver_at is not None)
    except DomainError as exc:
        if exc.code is ErrorCode.RESTAURANT_CLOSED and restaurant.is_open:
            exc.message += " You can pre-order by choosing a delivery time."
            free = slots.available(session, restaurant, eta, now)
            exc.details["first_delivery_times"] = [s.isoformat() for s in free[:4]]
        raise
    if deliver_at:
        slots.check(session, restaurant, eta, deliver_at, now, changing=changing, placing=placing)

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
        eta_minutes=eta,
        budget_excess=max(0, total - who.default_budget) if who.default_budget else 0,
        deliver_at=deliver_at,
        changing=changing,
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
    deliver_at: datetime | None = None,
) -> OrderPreview:
    quote = _quote(session, who, address_id, max_total, now, deliver_at)
    # Only the newest preview can be confirmed.
    carts.invalidate_confirmations(session, quote.cart.id, now)
    shown = {
        "items": [line.model_dump(mode="json") for line in quote.lines],
        "total": quote.total,
        "eta_minutes": quote.eta_minutes,
        "max_total": max_total,
        "budget_excess": quote.budget_excess,
        "deliver_at": quote.deliver_at.isoformat() if quote.deliver_at else None,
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
        deliver_at=quote.deliver_at,
        changes_order_id=quote.changing.id if quote.changing else None,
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
        agreed_time = record.snapshot.get("deliver_at")
        quote = _quote(
            session,
            who,
            record.address_id,
            record.snapshot["max_total"],
            now,
            datetime.fromisoformat(agreed_time) if agreed_time else None,
            placing=True,
        )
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
        message=(
            "Pre-order changed."
            if quote.changing
            else "Pre-order scheduled."
            if quote.deliver_at
            else "Order placed."
        ),
        order=order_view(_save_order(session, who, quote, record, now), quote.restaurant.name, now),
        total=quote.total,
    )


def next_due(order: Order) -> datetime | None:
    settings = get_settings()
    return due_at(
        order.status,
        starts_at=order.starts_at,
        prep_minutes=order.prep_minutes,
        eta_minutes=order.eta_minutes,
        scale=settings.order_time_scale,
        preorder_lead=settings.preorder_lead_minutes if order.scheduled_for else None,
    )


def schedule(order: Order, deliver_at: datetime) -> None:
    """Set when a pre-order is cooked, so that the food arrives at `deliver_at`."""
    order.scheduled_for = deliver_at
    order.starts_at = deliver_at - timedelta(
        minutes=order.eta_minutes * get_settings().order_time_scale
    )
    order.next_transition_at = next_due(order)


def _save_order(
    session: Session, who: Principal, quote: Quote, record: OrderConfirmation, now: datetime
) -> Order:
    order = quote.changing or Order(
        user_id=who.user_id,
        restaurant_id=quote.restaurant.id,
        status=OrderStatus.SCHEDULED if quote.deliver_at else OrderStatus.PLACED,
        placed_at=now,
        starts_at=now,
    )
    if quote.changing:
        order.items = []
        session.flush()  # the old lines go first: a dish appears once in an order
    else:
        order.events = [OrderStatusEvent(status=order.status, at=now)]
    order.confirmation_id = record.id
    order.delivery_address = quote.delivery().model_dump(mode="json")
    order.subtotal = quote.subtotal
    order.charges = [c.model_dump() for c in quote.charges]
    order.charges_total = quote.total - quote.subtotal
    order.total = quote.total
    order.prep_minutes = quote.prep_minutes
    order.eta_minutes = quote.eta_minutes
    order.items = [
        OrderItem(
            dish_id=line.dish_id,
            dish_name=line.name,
            unit_price=line.unit_price,
            quantity=line.quantity,
        )
        for line in quote.lines
    ]
    if quote.deliver_at:
        schedule(order, quote.deliver_at)
    else:
        order.next_transition_at = next_due(order)
    session.add(order)
    quote.cart.status = CartStatus.ORDERED
    quote.cart.changing_order_id = None
    session.flush()
    return order


def order_view(
    order: Order, restaurant_name: str, now: datetime, problem: str | None = None
) -> OrderView:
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
            order.starts_at + timedelta(minutes=minutes) if order.next_transition_at else None
        ),
        is_preorder=order.scheduled_for is not None,
        scheduled_for=order.scheduled_for,
        can_cancel=order.status in CANCELLABLE,
        can_change=can_change(order, now),
        changes_until=(order.next_transition_at if order.status is OrderStatus.SCHEDULED else None),
        problem=problem,
        status_reason=order.status_reason,
        history=[StatusEvent(status=e.status, at=e.at) for e in order.events],
    )


def view_order(session: Session, who: Principal, order: Order, now: datetime) -> OrderView:
    restaurant = catalog.restaurant(session, order.restaurant_id)
    if restaurant is None:
        raise RuntimeError("order refers to a missing restaurant")
    waiting = order.status is OrderStatus.SCHEDULED
    problem = release_problem(session, who, order, restaurant) if waiting else None
    return order_view(order, restaurant.name, now, problem)


def release_problem(
    session: Session, who: Principal, order: Order, restaurant: Restaurant
) -> str | None:
    """Why a waiting pre-order could not be cooked, judged by how things are now."""
    if not restaurant.is_open:
        return f"{restaurant.name} is closed and is not taking orders."
    if order.scheduled_for and not slots.fits_hours(
        restaurant, order.eta_minutes, order.scheduled_for
    ):
        return (
            f"{restaurant.name} changed its opening hours to {restaurant.open_hours} India time, "
            "so it cannot deliver at the time you chose."
        )
    for item in order.items:
        dish = catalog.dish(session, item.dish_id)
        if dish is None:
            return f"{item.dish_name} is no longer on the menu."
        try:
            check_dish(dish, who)
        except DomainError as exc:
            return exc.message
    return None


def locked(session: Session, who: Principal, order_id: uuid.UUID) -> Order:
    order = orders.lock(session, who.user_id, order_id)
    if order is None:
        raise DomainError(ErrorCode.NOT_FOUND, "You have no order with that id.")
    return order


def track_order(session: Session, who: Principal, order_id: uuid.UUID, now: datetime) -> OrderView:
    order = orders.get(session, who.user_id, order_id)
    if order is None:
        raise DomainError(ErrorCode.NOT_FOUND, "You have no order with that id.")
    return view_order(session, who, order, now)


def order_history(
    session: Session, who: Principal, now: datetime, limit: int = 20, offset: int = 0
) -> list[OrderView]:
    found = orders.history(session, who.user_id, limit, offset)
    return [view_order(session, who, o, now) for o in found]


def move_order(
    session: Session, order: Order, target: OrderStatus, now: datetime, reason: str | None = None
) -> None:
    ensure_transition(order.status, target)
    order.status = target
    order.status_reason = reason
    order.next_transition_at = next_due(order)
    session.add(OrderStatusEvent(order_id=order.id, status=target, at=now))
    session.flush()


def cancel_order(session: Session, who: Principal, order_id: uuid.UUID, now: datetime) -> OrderView:
    order = locked(session, who, order_id)
    move_order(session, order, OrderStatus.CANCELLED, now)
    session.expire(order)
    return view_order(session, who, order, now)
