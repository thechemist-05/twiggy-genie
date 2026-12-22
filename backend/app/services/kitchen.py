"""What a restaurant sees: the orders to cook now and the pre-orders still to come."""

from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.config import get_settings
from app.domain.enums import OrderStatus
from app.errors import DomainError, ErrorCode
from app.models import KitchenKey, Order, Restaurant
from app.repositories import catalog, orders
from app.schemas import KitchenItem, KitchenOrder, KitchenQueue
from app.security import digest, new_secret


def create_key(session: Session, restaurant_id: str) -> str:
    """Make a restaurant's key and end its earlier one. Only a hash is stored."""
    if catalog.restaurant(session, restaurant_id) is None:
        raise DomainError(ErrorCode.NOT_FOUND, f"There is no restaurant {restaurant_id}.")
    key = new_secret("ktn")
    row = insert(KitchenKey).values(restaurant_id=restaurant_id, key_hash=digest(key))
    session.execute(
        row.on_conflict_do_update(index_elements=["restaurant_id"], set_={"key_hash": digest(key)})
    )
    return key


def authenticate(session: Session, key: str) -> Restaurant:
    restaurant = session.scalar(
        select(Restaurant)
        .join(KitchenKey, KitchenKey.restaurant_id == Restaurant.id)
        .where(KitchenKey.key_hash == digest(key))
    )
    if restaurant is None:
        raise DomainError(ErrorCode.UNAUTHENTICATED, "This restaurant key is not valid.")
    return restaurant


def queue(session: Session, restaurant: Restaurant, now: datetime) -> KitchenQueue:
    active: list[KitchenOrder] = []
    scheduled: list[KitchenOrder] = []
    for order in orders.for_kitchen(session, restaurant.id):
        waiting = order.status is OrderStatus.SCHEDULED
        (scheduled if waiting else active).append(_view(order, waiting))
    return KitchenQueue(
        restaurant_id=restaurant.id,
        restaurant_name=restaurant.name,
        open_hours=restaurant.open_hours,
        now=now,
        active=active,
        scheduled=scheduled,
    )


def _view(order: Order, waiting: bool) -> KitchenOrder:
    minutes = order.eta_minutes * get_settings().order_time_scale
    return KitchenOrder(
        order_id=order.id,
        status=order.status,
        is_preorder=order.scheduled_for is not None,
        placed_at=order.placed_at,
        arrives_at=order.next_transition_at if waiting else None,
        start_cooking_at=order.starts_at,
        deliver_at=order.starts_at + timedelta(minutes=minutes),
        items=[
            KitchenItem(dish_id=i.dish_id, name=i.dish_name, quantity=i.quantity)
            for i in order.items
        ],
    )
