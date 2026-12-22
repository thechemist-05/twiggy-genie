"""What a person usually orders from each restaurant.

It is worked out from their own orders each time, so nothing can be remembered that did not happen.
Only their choices are stored: memory switched off, a restaurant forgotten, or a usual they edited.
"""

from collections import Counter
from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from app.domain.enums import OrderStatus
from app.errors import DomainError, ErrorCode
from app.models import Order
from app.repositories import catalog, orders, preferences
from app.schemas import CartView, ItemInput, MemoryView, Usual, UsualItem
from app.services import carts
from app.services.accounts import Principal
from app.services.catalog import closed, conflicts_for

_SETTINGS, _USUAL, _FORGOTTEN = "memory", "usual:", "forgotten:"
_ORDERS_READ = 100


def view(session: Session, who: Principal, now: datetime) -> MemoryView:
    stored = preferences.all_for(session, who.user_id)
    if not stored.get(_SETTINGS, {}).get("enabled", True):
        return MemoryView(enabled=False, usuals=[])
    by_restaurant: dict[str, list[Order]] = {}
    for order in orders.history(session, who.user_id, _ORDERS_READ, 0):  # newest first
        forgotten = stored.get(_FORGOTTEN + order.restaurant_id)
        if forgotten and order.placed_at <= datetime.fromisoformat(forgotten["at"]):
            continue
        if order.status is not OrderStatus.CANCELLED:
            by_restaurant.setdefault(order.restaurant_id, []).append(order)
    usuals = [
        _usual(session, who, past, stored.get(_USUAL + restaurant_id), now)
        for restaurant_id, past in by_restaurant.items()
    ]
    usuals.sort(key=lambda u: (-u.times_ordered, u.restaurant_name))
    return MemoryView(enabled=True, usuals=usuals)


def _usual(
    session: Session,
    who: Principal,
    past: list[Order],
    edited: dict[str, Any] | None,
    now: datetime,
) -> Usual:
    baskets = [tuple(sorted((i.dish_id, i.quantity) for i in o.items)) for o in past]
    counts = Counter(baskets)
    # The most frequent basket. Between equals, the latest, because baskets are newest first.
    chosen = max(counts, key=lambda b: (counts[b], -baskets.index(b)))
    wanted = [(i["dish_id"], i["quantity"]) for i in edited["items"]] if edited else list(chosen)
    items, problems = [], []
    restaurant = None
    for dish_id, quantity in wanted:
        dish = catalog.dish(session, dish_id)
        if dish is None:
            continue
        restaurant = dish.restaurant
        items.append(
            UsualItem(dish_id=dish.id, name=dish.name, quantity=quantity, price=dish.price)
        )
        problems += [c.message for c in conflicts_for(dish, who)]
        if not dish.is_available:
            problems.append(f"{dish.name} is not available now.")
    # Outside its hours a restaurant still takes pre-orders, so only a real closure is a problem.
    if restaurant and not restaurant.is_open and (reason := closed(restaurant, now)):
        problems.append(reason)
    return Usual(
        restaurant_id=past[0].restaurant_id,
        restaurant_name=restaurant.name if restaurant else past[0].restaurant_id,
        items=items,
        times_ordered=len(past),
        last_ordered_at=past[0].placed_at,
        edited=edited is not None,
        problems=problems,
    )


def _find(session: Session, who: Principal, restaurant_id: str, now: datetime) -> Usual:
    for usual in view(session, who, now).usuals:
        if usual.restaurant_id == restaurant_id:
            return usual
    raise DomainError(ErrorCode.NOT_FOUND, "You have no usual order from that restaurant.")


def switch(session: Session, who: Principal, enabled: bool, now: datetime) -> MemoryView:
    preferences.put(session, who.user_id, _SETTINGS, {"enabled": enabled}, now)
    return view(session, who, now)


def edit(
    session: Session, who: Principal, restaurant_id: str, items: list[ItemInput], now: datetime
) -> MemoryView:
    _find(session, who, restaurant_id, now)
    quantities: Counter[str] = Counter()
    for item in items:
        dish = catalog.dish(session, item.dish_id)
        if dish is None or dish.restaurant_id != restaurant_id:
            raise DomainError(ErrorCode.VALIDATION, f"{item.dish_id} is not on this menu.")
        quantities[item.dish_id] += item.quantity
    value = {"items": [{"dish_id": d, "quantity": q} for d, q in quantities.items()]}
    preferences.put(session, who.user_id, _USUAL + restaurant_id, value, now)
    return view(session, who, now)


def forget(session: Session, who: Principal, restaurant_id: str, now: datetime) -> MemoryView:
    """Ignore everything ordered there until now. The orders themselves stay in the history."""
    _find(session, who, restaurant_id, now)
    preferences.remove(session, who.user_id, _USUAL + restaurant_id)
    preferences.put(session, who.user_id, _FORGOTTEN + restaurant_id, {"at": now.isoformat()}, now)
    return view(session, who, now)


def order_again(session: Session, who: Principal, restaurant_id: str, now: datetime) -> CartView:
    """Put the usual in the cart. Every normal cart rule applies to each dish."""
    usual = _find(session, who, restaurant_id, now)
    cart = carts.view_cart(session, who, now)
    for item in usual.items:
        cart = carts.change_item(session, who, item.dish_id, item.quantity, now, mode="set")
    return cart
