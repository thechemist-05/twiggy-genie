"""Moves orders through their lifecycle when each step falls due."""

import logging
import threading
from datetime import datetime

from sqlalchemy.orm import Session

from app.clock import utc_now
from app.config import get_settings
from app.db import transaction
from app.domain.order_state import NEXT
from app.repositories import orders
from app.services.orders import move_order

log = logging.getLogger(__name__)


def advance_due_orders(session: Session, now: datetime, limit: int = 100) -> int:
    """Advance each due order, by several steps if the service was down. Returns steps taken."""
    steps = 0
    for order in orders.lock_due(session, now, limit):
        while order.next_transition_at is not None and order.next_transition_at <= now:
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
                    steps = advance_due_orders(session, utc_now())
                if steps:
                    log.info("orders advanced", extra={"steps": steps})
            except Exception:
                log.exception("order status pass failed; retrying")
