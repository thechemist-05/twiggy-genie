"""Which delivery times a pre-order can have, and how many each one takes."""

from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.config import get_settings
from app.domain.hours import ALWAYS, IST, can_deliver_at, delivery_slots
from app.errors import DomainError, ErrorCode
from app.models import Order, Restaurant
from app.repositories import orders
from app.schemas import DeliveryDay, DeliveryTimes


def _hours(restaurant: Restaurant) -> str:
    return restaurant.open_hours if get_settings().enforce_open_hours else ALWAYS


def _notice(eta_minutes: int) -> timedelta:
    """From the restaurant receiving a pre-order to the food arriving."""
    return timedelta(minutes=eta_minutes + get_settings().preorder_lead_minutes)


def fits_hours(restaurant: Restaurant, eta_minutes: int, at: datetime) -> bool:
    return can_deliver_at(_hours(restaurant), at, _notice(eta_minutes))


def available(
    session: Session,
    restaurant: Restaurant,
    eta_minutes: int,
    now: datetime,
    changing: Order | None = None,
) -> list[datetime]:
    """Every free time, soonest first. `changing` is the order that would move, if any."""
    if not restaurant.is_open:
        return []
    settings = get_settings()
    slots = delivery_slots(
        _hours(restaurant),
        now,
        notice=_notice(eta_minutes),
        every=timedelta(minutes=settings.preorder_slot_minutes),
        days=settings.preorder_days,
    )
    taken = orders.scheduled_counts(session, restaurant.id, now, changing.id if changing else None)
    return [slot for slot in slots if taken.get(slot, 0) < settings.preorders_per_slot]


def by_day(restaurant: Restaurant, now: datetime, slots: list[datetime]) -> DeliveryTimes:
    days: dict[str, list[datetime]] = {}
    for slot in slots:
        days.setdefault(slot.astimezone(IST).date().isoformat(), []).append(slot)
    return DeliveryTimes(
        restaurant_id=restaurant.id,
        open_hours=restaurant.open_hours,
        timezone=IST.key,
        days=[DeliveryDay(date=day, times=times) for day, times in days.items()],
    )


def check(
    session: Session,
    restaurant: Restaurant,
    eta_minutes: int,
    deliver_at: datetime,
    now: datetime,
    *,
    changing: Order | None = None,
    placing: bool = False,
) -> None:
    """Refuse a time the restaurant cannot deliver at.

    `placing` allows for the minutes spent reading a preview: the lead time may be used up, but not
    the cooking or travel time. It also holds the time until the transaction ends, so that two
    people cannot both take its last place.
    """
    settings = get_settings()
    if not restaurant.is_open:
        raise DomainError(
            ErrorCode.RESTAURANT_CLOSED,
            f"{restaurant.name} is closed and is not taking orders.",
            restaurant_id=restaurant.id,
        )
    local = deliver_at.astimezone(IST)
    lead = timedelta(0) if placing else timedelta(minutes=settings.preorder_lead_minutes)
    problem = None
    if local.minute % settings.preorder_slot_minutes or local.second or local.microsecond:
        problem = f"Delivery times are {settings.preorder_slot_minutes} minutes apart."
    elif (local.date() - now.astimezone(IST).date()).days >= settings.preorder_days:
        problem = f"Orders can be scheduled up to {settings.preorder_days} days ahead."
    elif deliver_at < now + timedelta(minutes=eta_minutes) + lead:
        problem = "That is too soon to cook and deliver this order."
    elif not fits_hours(restaurant, eta_minutes, deliver_at):
        problem = (
            f"{restaurant.name} cannot deliver this order then. It is open "
            f"{restaurant.open_hours} India time and needs {eta_minutes} minutes."
        )
    else:
        if placing:
            orders.hold_slot(session, restaurant.id, deliver_at)
        taken = orders.scheduled_counts(
            session, restaurant.id, now, changing.id if changing else None
        )
        if taken.get(deliver_at, 0) >= settings.preorders_per_slot:
            problem = f"{restaurant.name} has no places left at that time."
    if problem:
        free = available(session, restaurant, eta_minutes, now, changing)
        free.sort(key=lambda slot: abs(slot - deliver_at))
        raise DomainError(
            ErrorCode.SLOT_UNAVAILABLE,
            f"{problem} Choose another delivery time.",
            nearest_times=[slot.isoformat() for slot in sorted(free[:4])],
        )
