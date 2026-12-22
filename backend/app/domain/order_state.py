"""The order state machine and its timetable."""

from datetime import datetime, timedelta

from app.domain.enums import OrderStatus as S
from app.errors import DomainError, ErrorCode

NEXT: dict[S, S] = {
    S.PLACED: S.ACCEPTED,
    S.ACCEPTED: S.PREPARING,
    S.PREPARING: S.OUT_FOR_DELIVERY,
    S.OUT_FOR_DELIVERY: S.DELIVERED,
}
CANCELLABLE = frozenset({S.PLACED, S.ACCEPTED})


def ensure_transition(current: S, target: S) -> None:
    if NEXT.get(current) is target or (target is S.CANCELLED and current in CANCELLABLE):
        return
    raise DomainError(
        ErrorCode.INVALID_TRANSITION,
        f"An order that is {current.value} cannot become {target.value}.",
        current=current.value,
        requested=target.value,
    )


def due_at(
    status: S, *, placed_at: datetime, prep_minutes: int, eta_minutes: int, scale: float
) -> datetime | None:
    """When an order in `status` moves on. Measured from placement, so a late run catches up and
    delivery still lands on the quoted time."""
    minutes = {
        S.PLACED: 1,
        S.ACCEPTED: 2,
        S.PREPARING: max(prep_minutes, 3),
        S.OUT_FOR_DELIVERY: max(eta_minutes, 4),
    }.get(status)
    return None if minutes is None else placed_at + timedelta(minutes=minutes * scale)
