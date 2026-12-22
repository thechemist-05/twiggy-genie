"""Moves orders through their lifecycle when each step falls due."""

import logging
import threading
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app import clock
from app.config import get_settings
from app.db import transaction
from app.domain.enums import OrderStatus
from app.domain.order_state import NEXT
from app.models import Order
from app.repositories import orders
from app.services.orders import move_order
from app.services.preorders import release

log = logging.getLogger(__name__)


def advance_due_orders(session: Session, now: datetime, limit: int = 100) -> int:
    """Advance each due order, by several steps if the service was down. Returns steps taken.

    What is due is read from the database, so nothing is lost when the server restarts. Each order
    stands alone: one that fails is put back a minute and does not hold up the others.
    """
    steps = 0
    for order_id in orders.due_ids(session, now, limit):
        try:
            with session.begin_nested():
                order = orders.lock_if_due(session, order_id, now)
                if order is not None:
                    steps += _advance(session, order, now)
        except Exception:
            log.exception("an order could not be advanced", extra={"order_id": str(order_id)})
            with session.begin_nested():
                order = orders.lock_if_due(session, order_id, now)
                if order is not None:
                    order.next_transition_at = now + timedelta(minutes=1)
    return steps


def _advance(session: Session, order: Order, now: datetime) -> int:
    steps = 0
    while order.next_transition_at is not None and order.next_transition_at <= now:
        if order.status is OrderStatus.SCHEDULED:
            release(session, order, now)
        else:
            move_order(session, order, NEXT[order.status], now)
        steps += 1
    return steps


class OrderStatusService:
    """A background thread. Safe to run in several processes, because due rows are claimed."""

    def __init__(self) -> None:
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="order-status", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=10)

    def _run(self) -> None:
        interval = get_settings().order_status_interval_seconds
        while not self._stop.wait(interval):
            try:
                with transaction() as session:
                    steps = advance_due_orders(session, clock.utc_now())
                if steps:
                    log.info("orders advanced", extra={"steps": steps})
            except Exception:
                log.exception("order status pass failed; retrying")
