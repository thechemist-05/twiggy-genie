"""The backend for the browser tests in ../frontend/tests: the real application on a throwaway
database, with a scripted model in place of Gemini and a clock the tests can move.

    uv run python -m tests.browser_server

A POST to http://127.0.0.1:8128/<minutes> moves the clock.
"""

import signal
import sys
import time
from collections.abc import AsyncIterator, Sequence
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, HTTPServer

from app.agent.provider import ModelTurn, ProviderError, ToolCall, ToolSpec, ToolTurn, Turn
from app.domain.hours import IST
from evals.run import MovableClock, application

PORT, CONTROL_PORT = 8127, 8128


class EveningClock(MovableClock):
    """Starts at 19:30 in India today, when most restaurants are open."""

    def reset(self) -> None:
        now = datetime.now(UTC)
        evening = now.astimezone(IST).replace(hour=19, minute=30, second=0, microsecond=0)
        self.shift = evening - now


class BrowserModel:
    """Answers by keyword. The approval, order and preview messages come from Genie itself."""

    model = "scripted"

    async def stream(
        self, system: str, turns: Sequence[Turn], tools: Sequence[ToolSpec]
    ) -> AsyncIterator[str | ModelTurn]:
        last = turns[-1]
        said = next(t.text for t in reversed(turns) if hasattr(t, "text") and not _is_model(t))
        words = said.lower()
        if "outage" in words:
            raise ProviderError("scripted outage", retryable=True)
        calls: list[ToolCall] = []
        text = "Tell me what you feel like eating."
        if isinstance(last, ToolTurn):
            text = "**Mysore Masala Dosa** looks right:\n- ₹201\n- vegetarian\n<b>not bold</b>"
        elif "suggest" in words or "₹300" in words:
            calls = [ToolCall("search_restaurants", {"query": "dosa", "max_price": 300}, "1")]
        elif "feast" in words:
            calls = [
                ToolCall("add_to_cart", {"dish_id": "D0001", "quantity": 11}, "1"),
                ToolCall("preview_order", {}, "2"),
            ]
        elif "dosa" in words:
            calls = [
                ToolCall("add_to_cart", {"dish_id": "D0001"}, "1"),
                ToolCall("preview_order", {}, "2"),
            ]
        if not calls:
            for part in text.split(" "):
                yield part + " "
        yield ModelTurn("" if calls else text, tuple(calls))


def _is_model(turn: Turn) -> bool:
    return isinstance(turn, ModelTurn)


def main() -> None:
    clock = EveningClock()

    class Control(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            clock.wait(int(self.path.strip("/")))
            self.send_response(204)
            self.end_headers()

        def log_message(self, *_: object) -> None: ...

    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    limits = {"LOGIN_ATTEMPTS_PER_MINUTE": "1000", "CHAT_MESSAGES_PER_MINUTE": "1000"}
    status = {"ORDER_STATUS_ENABLED": "true", "ORDER_STATUS_INTERVAL_SECONDS": "0.2"}
    with application(BrowserModel(), clock, PORT, **limits, **status) as url:
        print(f"ready on {url} at {time.strftime('%H:%M')}", flush=True)
        HTTPServer(("127.0.0.1", CONTROL_PORT), Control).serve_forever()


if __name__ == "__main__":
    main()
