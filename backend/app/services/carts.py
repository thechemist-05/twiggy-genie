"""The cart, and the checks that every item must pass."""

from collections.abc import Sequence
from datetime import datetime
from functools import partial
from typing import Literal

from sqlalchemy.orm import Session

from app.config import get_settings
from app.domain.geo import travel_minutes
from app.errors import DomainError, ErrorCode
from app.models import Cart, CartItem, Dish, Restaurant
from app.repositories import carts, catalog
from app.schemas import CartLine, CartView, Charge, Notice
from app.services.accounts import Principal
from app.services.catalog import (
    Point,
    closed,
    conflicts_for,
    distance_to,
    restaurant_view,
    user_point,
)

MAX_QUANTITY = 50


def check_dish(dish: Dish, who: Principal) -> None:
    """Allergens first: the most serious reason is the one reported."""
    if conflicts := conflicts_for(dish, who):
        first = conflicts[0]
        raise DomainError(
            first.code,
            " ".join(c.message for c in conflicts),
            dish_id=dish.id,
            allergens=[a for c in conflicts for a in c.allergens],
            all_codes=[c.code.value for c in conflicts],
        )
    if not dish.is_available:
        raise DomainError(
            ErrorCode.DISH_UNAVAILABLE, f"{dish.name} is not available.", dish_id=dish.id
        )


def check_restaurant(restaurant: Restaurant, point: Point, now: datetime) -> None:
    if reason := closed(restaurant, now):
        raise DomainError(
            ErrorCode.RESTAURANT_CLOSED,
            reason,
            restaurant_id=restaurant.id,
            open_hours=restaurant.open_hours,
        )
    km = distance_to(restaurant, point)
    if km > get_settings().delivery_radius_km:
        raise DomainError(
            ErrorCode.OUT_OF_DELIVERY_AREA,
            f"{restaurant.name} is {km:.0f} km away, beyond its delivery area.",
            restaurant_id=restaurant.id,
        )


def charges() -> list[Charge]:
    settings = get_settings()
    lines = [("Delivery fee", settings.delivery_fee), ("Platform fee", settings.platform_fee)]
    return [Charge(label=label, amount=amount) for label, amount in lines if amount]


def cart_lines(rows: Sequence[tuple[CartItem, Dish]]) -> list[CartLine]:
    return [
        CartLine(
            dish_id=dish.id,
            name=dish.name,
            quantity=item.quantity,
            unit_price=dish.price,
            line_total=dish.price * item.quantity,
            veg_type=dish.veg_type,
            jain_friendly=dish.jain_friendly,
            spice_level=dish.spice_level,
            allergens=sorted(a.allergen_code for a in dish.allergens),
        )
        for item, dish in rows
    ]


def total_warnings(total: int, who: Principal) -> list[Notice]:
    notices = []
    if who.default_budget is not None and total > who.default_budget:
        over = total - who.default_budget
        message = f"The total is ₹{over} over your usual budget of ₹{who.default_budget}."
        notices.append(Notice(code="OVER_BUDGET", message=message))
    threshold = get_settings().high_value_threshold
    if total > threshold:
        message = f"Orders above ₹{threshold} must be confirmed twice."
        notices.append(Notice(code="HIGH_VALUE", message=message))
    return notices


def eta_minutes(rows: Sequence[tuple[CartItem, Dish]], restaurant: Restaurant, at: Point) -> int:
    """Dishes are cooked side by side, so the slowest one sets the preparation time."""
    return max(d.prep_minutes for _, d in rows) + travel_minutes(distance_to(restaurant, at))


def view_cart(session: Session, who: Principal, now: datetime) -> CartView:
    cart = carts.active(session, who.user_id)
    rows = carts.items(session, cart.id) if cart else []
    restaurant = (
        catalog.restaurant(session, cart.restaurant_id) if cart and cart.restaurant_id else None
    )
    if not rows or restaurant is None:
        return CartView(
            restaurant=None,
            items=[],
            subtotal=0,
            charges=[],
            total=0,
            eta_minutes=None,
            warnings=[],
        )
    point = user_point(session, who)
    lines, extra = cart_lines(rows), charges()
    subtotal = sum(line.line_total for line in lines)
    total = subtotal + sum(c.amount for c in extra)

    # Things may have changed since the item was added, so everything is checked again.
    warnings: list[Notice] = []
    checks = [partial(check_restaurant, restaurant, point, now)]
    checks += [partial(check_dish, dish, who) for _, dish in rows]
    for check in checks:
        try:
            check()
        except DomainError as exc:
            warnings.append(Notice(code=exc.code.value, message=exc.message))
    return CartView(
        restaurant=restaurant_view(restaurant, point, now),
        items=lines,
        subtotal=subtotal,
        charges=extra,
        total=total,
        eta_minutes=eta_minutes(rows, restaurant, point),
        warnings=warnings + total_warnings(total, who),
    )


def _touch(session: Session, cart: Cart, now: datetime) -> None:
    """Every change bumps the version and cancels any confirmation already issued."""
    cart.version += 1
    session.flush()
    carts.invalidate_confirmations(session, cart.id, now)


def _find(rows: Sequence[tuple[CartItem, Dish]], dish_id: str) -> CartItem | None:
    return next((item for item, _ in rows if item.dish_id == dish_id), None)


def change_item(
    session: Session,
    who: Principal,
    dish_id: str,
    quantity: int,
    now: datetime,
    *,
    mode: Literal["add", "set", "update"] = "add",
) -> CartView:
    """The single path by which food enters a cart.

    `set` means exactly this many, whether or not the dish is there yet. `update` is `set` for a
    dish that must already be there, so a stale page cannot bring back something removed.
    """
    if quantity < 1:
        raise DomainError(ErrorCode.VALIDATION, "The quantity must be at least 1.")
    dish = catalog.dish(session, dish_id)
    if dish is None:
        raise DomainError(ErrorCode.NOT_FOUND, f"There is no dish {dish_id}.")
    check_dish(dish, who)
    check_restaurant(dish.restaurant, user_point(session, who), now)

    cart = carts.lock_or_create_active(session, who.user_id)
    rows = carts.items(session, cart.id)
    if rows and cart.restaurant_id != dish.restaurant_id:
        raise DomainError(
            ErrorCode.DIFFERENT_RESTAURANT,
            "Your cart has dishes from another restaurant. Empty it to order from this one.",
            cart_restaurant_id=cart.restaurant_id,
            dish_restaurant_id=dish.restaurant_id,
        )
    item = _find(rows, dish_id)
    if mode == "update" and item is None:
        raise DomainError(ErrorCode.NOT_FOUND, f"{dish.name} is not in your cart.")
    wanted = quantity + (item.quantity if item and mode == "add" else 0)
    if wanted > MAX_QUANTITY:
        raise DomainError(
            ErrorCode.VALIDATION, f"A cart can hold at most {MAX_QUANTITY} of one dish."
        )
    if item:
        item.quantity = wanted
    else:
        cart.restaurant_id = dish.restaurant_id
        session.flush()
        session.add(
            CartItem(
                cart_id=cart.id,
                restaurant_id=dish.restaurant_id,
                dish_id=dish.id,
                quantity=wanted,
                created_at=now,
            )
        )
    _touch(session, cart, now)
    return view_cart(session, who, now)


def remove_item(session: Session, who: Principal, dish_id: str, now: datetime) -> CartView:
    """Always allowed, even when the restaurant is closed or the dish has become unsuitable."""
    cart = carts.lock_active(session, who.user_id)
    rows = carts.items(session, cart.id) if cart else []
    item = _find(rows, dish_id)
    if cart is None or item is None:
        raise DomainError(ErrorCode.NOT_FOUND, f"{dish_id} is not in your cart.")
    session.delete(item)
    session.flush()
    if len(rows) == 1:
        cart.restaurant_id = None
    _touch(session, cart, now)
    return view_cart(session, who, now)


def clear(session: Session, who: Principal, now: datetime) -> CartView:
    cart = carts.lock_active(session, who.user_id)
    if cart:
        for item, _ in carts.items(session, cart.id):
            session.delete(item)
        session.flush()
        cart.restaurant_id = None
        _touch(session, cart, now)
    return view_cart(session, who, now)
