"""Tests run against real PostgreSQL, in a throwaway database, on a schema built by migrations."""

import os
import socket
import threading
import time
import uuid
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from pathlib import Path

import httpx2
import pytest
import uvicorn
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Connection, Engine, create_engine, make_url, text
from sqlalchemy.orm import Session

from app import db
from app.api.deps import limiter
from app.config import get_settings
from app.domain.hours import IST
from app.ingest.pipeline import Dataset, import_dataset, load_dataset
from app.main import create_app
from tests.helpers import Api, ScriptedModel

BACKEND = Path(__file__).resolve().parent.parent
DATA_DIR = BACKEND.parent / "data" / "raw"


@pytest.fixture(scope="session")
def database_url() -> Iterator[str]:
    base = make_url(get_settings().database_url)
    name = f"twiggy_test_{uuid.uuid4().hex[:8]}"
    admin = create_engine(base, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f'CREATE DATABASE "{name}"'))
    url = base.set(database=name).render_as_string(hide_password=False)
    previous = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = url  # the application under test uses this database too
    os.environ["ORDER_STATUS_ENABLED"] = "false"  # tests advance orders themselves
    os.environ["WEATHER_URL"] = ""  # no test depends on today's weather
    get_settings.cache_clear()
    db.get_engine.cache_clear()
    yield url
    db.get_engine().dispose()
    if previous is None:
        del os.environ["DATABASE_URL"]
    else:
        os.environ["DATABASE_URL"] = previous
    with admin.connect() as conn:
        conn.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))
    admin.dispose()


@pytest.fixture(scope="session")
def alembic_config(database_url: str) -> Config:
    config = Config(BACKEND / "alembic.ini")
    config.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))
    return config


@pytest.fixture(scope="session")
def dataset() -> Dataset:
    return load_dataset(DATA_DIR)


@pytest.fixture(scope="session")
def engine(database_url: str, alembic_config: Config, dataset: Dataset) -> Iterator[Engine]:
    """Migrated and seeded once. Each test then works inside a transaction that is rolled back."""
    command.upgrade(alembic_config, "head")
    engine = create_engine(database_url)
    with engine.begin() as conn:
        import_dataset(conn, dataset)
    yield engine
    engine.dispose()


@pytest.fixture
def conn(engine: Engine) -> Iterator[Connection]:
    with engine.connect() as connection:
        transaction = connection.begin()
        yield connection
        transaction.rollback()


@pytest.fixture
def session(conn: Connection) -> Iterator[Session]:
    with Session(conn, join_transaction_mode="create_savepoint") as session:
        yield session


class Clock:
    """Time as the application sees it. Starts at a Monday lunchtime, when most places are open."""

    def __init__(self) -> None:
        self.now = datetime(2026, 12, 21, 13, 0, tzinfo=IST)

    def at(self, hour: int, minute: int = 0) -> None:
        self.now = self.now.replace(hour=hour, minute=minute)


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> Clock:
    fake = Clock()
    monkeypatch.setattr("app.clock.utc_now", lambda: fake.now.astimezone(UTC))
    return fake


@pytest.fixture
def client(engine: Engine, clock: Clock) -> Iterator[TestClient]:
    limiter.reset()
    with TestClient(create_app()) as test_client:
        yield test_client


@pytest.fixture
def new_user(client: TestClient) -> Callable[..., Api]:
    def create(diet: str = "nonveg", city: str = "Bengaluru", **fields: object) -> Api:
        body = {"diet": diet, "city": city, **fields}
        response = client.post("/api/eval/token", json=body)
        assert response.status_code == 200, response.text
        return Api(client, response.json()["token"])

    return create


@pytest.fixture
def edit(engine: Engine) -> Iterator[Callable[..., None]]:
    """Change catalogue rows for one test, then restore the dataset values."""
    undo: list[tuple[str, dict[str, object]]] = []

    def change(table: str, row_id: str, column: str, value: object) -> None:
        with engine.begin() as conn:
            old = conn.scalar(text(f"SELECT {column} FROM {table} WHERE id = :id"), {"id": row_id})
            statement = f"UPDATE {table} SET {column} = :value WHERE id = :id"
            conn.execute(text(statement), {"value": value, "id": row_id})
            undo.append((statement, {"value": old, "id": row_id}))

    yield change
    with engine.begin() as conn:
        for statement, values in reversed(undo):
            conn.execute(text(statement), values)


@pytest.fixture(scope="session")
def model() -> ScriptedModel:
    return ScriptedModel()


@pytest.fixture(scope="session")
def server(engine: Engine, model: ScriptedModel) -> Iterator[str]:
    """The whole application on a real port, with a scripted model in place of Gemini."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    os.environ["INTERNAL_MCP_URL"] = f"{url}/mcp"
    get_settings.cache_clear()
    runner = uvicorn.Server(uvicorn.Config(create_app(model), port=port, log_level="warning"))
    thread = threading.Thread(target=runner.run, daemon=True)
    thread.start()
    while not runner.started:
        assert thread.is_alive(), "server failed to start"
        time.sleep(0.05)
    yield url
    runner.should_exit = True
    thread.join(timeout=10)


@pytest.fixture
def token(server: str, clock: Clock) -> Callable[..., str]:
    limiter.reset()

    def create(diet: str = "nonveg", city: str = "Bengaluru", **fields: object) -> str:
        body = {"diet": diet, "city": city, **fields}
        return str(httpx2.post(f"{server}/api/eval/token", json=body).json()["token"])

    return create
