"""Opening hours, read in India Standard Time."""

from datetime import datetime, time
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")


def within_hours(open_hours: str, now: datetime) -> bool:
    """The opening minute is included and the closing minute is not. 18:00-02:00 spans midnight."""
    opens, closes = (time.fromisoformat(part) for part in open_hours.split("-"))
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
