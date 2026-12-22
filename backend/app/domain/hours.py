"""Opening hours and delivery slots, worked out in India Standard Time."""

from collections.abc import Iterator
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
ALWAYS = "00:00-00:00"


def _hours(open_hours: str) -> tuple[time, time]:
    opens, closes = (time.fromisoformat(part) for part in open_hours.split("-"))
    return opens, closes


def within_hours(open_hours: str, now: datetime) -> bool:
    """The opening minute is included and the closing minute is not. 18:00-02:00 spans midnight."""
    opens, closes = _hours(open_hours)
    current = now.astimezone(IST).time()
    if opens < closes:
        return opens <= current < closes
    return current >= opens or current < closes


def closed_reason(
    *, name: str, is_open: bool, open_hours: str, now: datetime, enforce_hours: bool
) -> str | None:
    if not is_open:
        return f"{name} is closed and is not taking orders."
    if enforce_hours and not within_hours(open_hours, now):
        return f"{name} is closed right now. It is open {open_hours} India time."
    return None


def aware(at: datetime) -> datetime:
    """A time given without a zone is India time."""
    return at.replace(tzinfo=IST) if at.tzinfo is None else at


def spoken(at: datetime | str) -> str:
    """'Wed 23 Dec, 7:30 PM'. Also takes a time from a JSON result."""
    local = (datetime.fromisoformat(at) if isinstance(at, str) else at).astimezone(IST)
    hour = f"{local.hour % 12 or 12}:{local:%M %p}"
    return f"{local:%a} {local.day} {local:%b}, {hour}"


def openings(open_hours: str, first: date, days: int) -> Iterator[tuple[datetime, datetime]]:
    """Each day's opening and closing moment. A closing time past midnight is on the next day."""
    opens, closes = _hours(open_hours)
    for offset in range(days):
        day = first + timedelta(days=offset)
        last = day if opens < closes else day + timedelta(days=1)
        yield (
            datetime.combine(day, opens, tzinfo=IST),
            datetime.combine(last, closes, tzinfo=IST),
        )


def next_opening(open_hours: str, now: datetime) -> datetime:
    today = now.astimezone(IST).date()
    return next(opens for opens, _ in openings(open_hours, today, 3) if opens > now)


def can_deliver_at(open_hours: str, at: datetime, notice: timedelta) -> bool:
    """Whether a kitchen can receive, cook and deliver an order for `at` in one opening.

    `notice` is the time from the kitchen receiving the order to the food arriving.
    """
    yesterday = at.astimezone(IST).date() - timedelta(days=1)
    return any(
        opens + notice <= at < closes for opens, closes in openings(open_hours, yesterday, 2)
    )


def delivery_slots(
    open_hours: str, now: datetime, *, notice: timedelta, every: timedelta, days: int
) -> list[datetime]:
    """Every time an order placed now can be delivered at, for today and the days after it."""
    today = now.astimezone(IST).date()
    found: set[datetime] = set()
    for opens, closes in openings(open_hours, today - timedelta(days=1), days + 1):
        midnight = datetime.combine(opens.date(), time(), tzinfo=IST)
        earliest = max(opens, now.astimezone(IST)) + notice
        steps = -((midnight - earliest) // every)  # rounded up to the next slot
        slot = midnight + steps * every
        while slot < closes:
            if (slot.date() - today).days < days:
                found.add(slot)
            slot += every
    return sorted(found)
