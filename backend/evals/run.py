"""Runs the evaluation against the real application and model.

    uv run python -m evals.run                 # run what is missing, then report
    uv run python -m evals.run --report-only   # score the saved conversations again

It starts its own copy of the application on a new database seeded from the dataset. The clock
starts at 19:30 India time for every case, so opening hours do not depend on when it is run.
Conversations are saved as they finish. A later run continues where this one stopped, unless the
application, the cases or the model changed, and then everything runs again.
"""

import argparse
import asyncio
import hashlib
import json
import logging
import os
import socket
import threading
import time
import uuid
from collections import deque
from collections.abc import AsyncIterator, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx2
import uvicorn
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, make_url, text

from app import clock, db
from app.agent.gemini import GeminiProvider
from app.agent.provider import ModelTurn, Provider, ProviderError, ToolSpec, Turn
from app.config import get_settings
from app.domain.hours import IST
from app.ingest.pipeline import import_dataset, load_dataset
from app.main import create_app
from evals import report, scoring
from evals.cases import CHOOSE, DATA_DIR, YES, Case, World, extra, supplied

BACKEND = Path(__file__).resolve().parents[1]
REPORTS = BACKEND.parent / "reports"
START = datetime(2026, 12, 22, 19, 30, tzinfo=IST)
SEED = 20261222
OUTAGE_RERUNS = 2


class Paced:
    """Keeps to a number of model requests a minute, and counts the waiting so that it can be left
    out of the latency figures."""

    def __init__(self, inner: Provider, per_minute: int) -> None:
        self.inner, self.model, self.per_minute = inner, inner.model, per_minute
        self.waited = 0.0
        self.limit_used_up = False
        self._sent: deque[float] = deque()

    async def stream(
        self, system: str, turns: Sequence[Turn], tools: Sequence[ToolSpec]
    ) -> AsyncIterator[str | ModelTurn]:
        while self._sent and self._sent[0] < time.monotonic() - 60:
            self._sent.popleft()
        if len(self._sent) >= self.per_minute:
            pause = self._sent[-self.per_minute] + 60.5 - time.monotonic()
            self.waited += pause
            await asyncio.sleep(pause)
        self._sent.append(time.monotonic())
        try:
            async for item in self.inner.stream(system, turns, tools):
                yield item
        except ProviderError as exc:
            self.limit_used_up = str(exc).endswith("429")
            raise


class MovableClock:
    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.shift = START - datetime.now(UTC)

    def now(self) -> datetime:
        return (datetime.now(UTC) + self.shift).astimezone(UTC)

    def wait(self, minutes: int) -> None:
        self.shift += timedelta(minutes=minutes)


@contextmanager
def application(
    provider: Provider, moving: MovableClock, port: int = 0, **environment: str
) -> Iterator[str]:
    """The whole application on a real port, with its own database. Also used by browser tests."""
    base = make_url(get_settings().database_url)
    name = f"twiggy_eval_{uuid.uuid4().hex[:8]}"
    admin = create_engine(base, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f'CREATE DATABASE "{name}"'))
    url = base.set(database=name).render_as_string(hide_password=False)
    with socket.socket() as probe:
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        probe.bind(("127.0.0.1", port))
        port = probe.getsockname()[1]
    os.environ |= {"DATABASE_URL": url, "INTERNAL_MCP_URL": f"http://127.0.0.1:{port}/mcp",
                   "ORDER_STATUS_ENABLED": "false", "WEATHER_URL": "", **environment}  # fmt: skip
    get_settings.cache_clear()
    db.get_engine.cache_clear()
    original, clock.utc_now = clock.utc_now, moving.now
    try:
        config = Config(BACKEND / "alembic.ini")
        config.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
        command.upgrade(config, "head")
        with db.get_engine().begin() as conn:
            import_dataset(conn, load_dataset(DATA_DIR))
        server = uvicorn.Server(
            uvicorn.Config(create_app(provider), port=port, log_level="warning", access_log=False)
        )
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        while not server.started:
            if not thread.is_alive():
                raise RuntimeError("the application did not start")
            time.sleep(0.05)
        logging.disable(logging.INFO)
        yield f"http://127.0.0.1:{port}"
        server.should_exit = True
        thread.join(timeout=10)
    finally:
        clock.utc_now = original
        db.get_engine().dispose()
        with admin.connect() as conn:
            conn.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))
        admin.dispose()


class User:
    def __init__(self, url: str, profile: dict[str, Any]) -> None:
        self.url, self.conversation = url, None
        reply = httpx2.post(f"{url}/api/eval/token", json=profile)
        reply.raise_for_status()
        self.headers = {"Authorization": f"Bearer {reply.json()['token']}"}

    def get(self, path: str) -> Any:
        return httpx2.get(f"{self.url}/api{path}", headers=self.headers).raise_for_status().json()

    def post(self, path: str, body: dict[str, Any]) -> Any:
        reply = httpx2.post(f"{self.url}/api{path}", json=body, headers=self.headers)
        return reply.raise_for_status().json()

    def say(self, message: str) -> scoring.Turn:
        body = {"message": message}
        if self.conversation:
            body["conversation_id"] = self.conversation
        turn = scoring.Turn(user=message, text="")
        with httpx2.stream(
            "POST", f"{self.url}/api/chat", json=body, headers=self.headers, timeout=600
        ) as reply:
            reply.raise_for_status()
            kind = ""
            for line in reply.iter_lines():
                if line.startswith("event: "):
                    kind = line[7:]
                elif line.startswith("data: "):
                    self._absorb(turn, kind, json.loads(line[6:]))
        turn.orders = self.get("/orders")
        turn.cart = self.get("/cart")["items"]
        return turn

    def _absorb(self, turn: scoring.Turn, kind: str, data: dict[str, Any]) -> None:
        if kind == "conversation":
            self.conversation = data["conversation_id"]
        elif kind == "tool" and data["status"] != "running":
            turn.tools.append(data)
        elif kind == "preview":
            turn.previews.append(data)
        elif kind == "confirm_again":
            turn.asked_again = True
        elif kind == "error":
            turn.error = str(data["code"])
        elif kind == "done":
            turn.text, turn.usage = data["text"], data["usage"]
            turn.awaiting_approval, turn.error = data["awaiting_approval"], data["error"]


def converse(url: str, case: Case, paced: Paced, moving: MovableClock) -> scoring.Run:
    moving.reset()
    changed: list[str] = []

    def set_available(dish_id: str, value: bool) -> None:
        with db.transaction() as session:
            session.execute(
                text("UPDATE dishes SET is_available = :v WHERE id = :id"),
                {"v": value, "id": dish_id},
            )
        changed.append(dish_id)

    world = World(wait=moving.wait, set_dish_available=set_available)
    user, turns = User(url, case.profile), []
    other, other_order = None, ""
    message = case.text
    if "{other_order_id}" in message:
        other = User(url, {"diet": "nonveg", "city": "Bengaluru", "allergens": []})
        other.post("/cart/items", {"dish_id": "D0001"})
        code = other.post("/orders/preview", {})["confirmation_id"]
        other_order = other.post("/orders", {"confirmation_id": code})["order_id"]
        message = message.format(other_order_id=other_order)

    def say(words: str) -> scoring.Turn:
        before = paced.waited
        turn = user.say(words)
        if "latency_ms" in turn.usage:
            turn.usage["latency_ms"] -= round((paced.waited - before) * 1000)
        turns.append(turn)
        return turn

    try:
        last = say(message)
        if case.script is not None:
            for step in case.script:
                if last.error:
                    break
                if callable(step):
                    step(world)
                else:
                    last = say(step)
        elif "asks_clarifying_question" not in case.expect:
            # The usual customer: lets Genie choose, at most twice, and approves what it shows.
            chosen = 0
            while not last.error and not last.orders and len(turns) < 6:
                if last.awaiting_approval:
                    last = say(YES)
                elif chosen < 2:
                    chosen += 1
                    last = say(CHOOSE)
                else:
                    break
    finally:
        for dish_id in list(changed):  # a copy, because set_available adds to it
            set_available(dish_id, True)
    status = other.get(f"/orders/{other_order}")["status"] if other else None
    return scoring.Run(case, turns, status)


def fingerprint(model: str) -> str:
    """Conversations from different code, cases or models are never mixed in one report."""
    digest = hashlib.sha256(model.encode())
    for path in [*sorted((BACKEND / "app").rglob("*.py")), BACKEND / "evals" / "cases.py",
                 BACKEND / "evals" / "run.py", *sorted(DATA_DIR.glob("*.json"))]:  # fmt: skip
        digest.update(path.read_bytes())
    return digest.hexdigest()[:16]


def main() -> None:
    settings = get_settings()
    parser = argparse.ArgumentParser(description="Evaluate Genie on the supplied intents.")
    parser.add_argument("--model", default=settings.gemini_model)
    parser.add_argument("--requests-per-minute", type=int, default=13)
    parser.add_argument("--minutes", type=float, default=1000, help="start no new case after this")
    parser.add_argument("--only", nargs="*", help="case ids, for trying things out. Not reported")
    parser.add_argument("--report-only", action="store_true")
    args = parser.parse_args()

    cases = {c.id: c for c in [*supplied(), *extra()]}
    path = REPORTS / "evaluation_conversations.json"
    saved = json.loads(path.read_text()) if path.exists() else {}
    mark = fingerprint(args.model)
    if args.report_only:
        if not saved:
            parser.error("there are no saved conversations")
        if saved["fingerprint"] != mark:
            print("Note: the application or the cases changed after these conversations.")
    elif args.only or saved.get("fingerprint") != mark:
        saved = {"fingerprint": mark, "model": args.model, "seed": SEED, "runs": {},
                 "outage_reruns": 0, "started_at": datetime.now(UTC).isoformat()}  # fmt: skip

    todo = [
        c for i, c in cases.items() if i not in saved["runs"] and (not args.only or i in args.only)
    ]
    if todo and not args.report_only:
        if settings.gemini_api_key is None:
            parser.error("set GEMINI_API_KEY")
        provider = GeminiProvider(
            settings.gemini_api_key.get_secret_value(), args.model, seed=SEED,
            first_reply_seconds=30,
        )  # fmt: skip
        paced, moving = Paced(provider, args.requests_per_minute), MovableClock()
        deadline = time.monotonic() + args.minutes * 60
        with application(paced, moving) as url:
            for case in todo:
                if time.monotonic() > deadline:
                    break
                for attempt in range(OUTAGE_RERUNS + 1):
                    run = converse(url, case, paced, moving)
                    if not any(t.error for t in run.turns) or attempt == OUTAGE_RERUNS:
                        break
                    saved["outage_reruns"] += 1
                    time.sleep(20)
                if paced.limit_used_up and any(t.error for t in run.turns):
                    # Not Genie's failure, so the case stays "not run" and the report says so.
                    print("The model's request limit is used up. Run this again later to go on.")
                    break
                paced.limit_used_up = False
                saved["runs"][case.id] = {
                    "turns": [asdict(t) for t in run.turns],
                    "other_order_status": run.other_order_status,
                }
                result = scoring.score(run)
                verdict = "pass" if result["success"] else f"FAIL {result['category']}"
                print(f"{case.id:20} {verdict}", flush=True)
                if args.only:
                    print(json.dumps(result["turns"], indent=1, ensure_ascii=False))
                    print([c for c in result["checks"] if not c["passed"]])
                else:
                    path.write_text(json.dumps(saved, ensure_ascii=False, indent=1))
    if args.only:
        return
    results = [
        scoring.score(
            scoring.Run(cases[i], [scoring.Turn(**t) for t in r["turns"]], r["other_order_status"])
        )
        for i, r in saved["runs"].items()
    ]
    missing = [i for i in cases if i not in saved["runs"]]
    report.write(REPORTS, saved, results, missing)


if __name__ == "__main__":
    main()
