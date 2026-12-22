"""The order state machine and its timetable."""

from datetime import datetime, timedelta

from app.domain.enums import OrderStatus as S
from app.errors import DomainError, ErrorCode

NEXT: dict[S, S] = {
    S.SCHEDULED: S.ACCEPTED,  # a pre-order is agreed to when it is placed
    S.PLACED: S.ACCEPTED,
    S.ACCEPTED: S.PREPARING,
    S.PREPARING: S.OUT_FOR_DELIVERY,
    S.OUT_FOR_DELIVERY: S.DELIVERED,
}
CANCELLABLE = frozenset({S.SCHEDULED, S.PLACED, S.ACCEPTED})  # until cooking starts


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
    status: S,
    *,
    starts_at: datetime,
    prep_minutes: int,
    eta_minutes: int,
    scale: float,
    preorder_lead: int | None = None,
) -> datetime | None:
    """When an order in `status` moves on. Measured from its start, so a late run catches up and
    delivery still lands on the quoted time.

    An ordinary order starts when it is placed. A pre-order starts when its cooking does, and
    reaches the restaurant `preorder_lead` minutes before that.
    """
    preorder = preorder_lead is not None
    minutes = {
        S.SCHEDULED: -(preorder_lead or 0),
        S.PLACED: 1,
        S.ACCEPTED: 0 if preorder else 2,
        S.PREPARING: max(prep_minutes, 3),
        S.OUT_FOR_DELIVERY: max(eta_minutes, 4),
    }.get(status)
    return None if minutes is None else starts_at + timedelta(minutes=minutes * scale)
