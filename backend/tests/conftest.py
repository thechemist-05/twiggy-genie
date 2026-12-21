"""Tests run against real PostgreSQL, in a throwaway database, on a schema built by migrations."""

import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Connection, Engine, create_engine, make_url, text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.ingest.pipeline import Dataset, import_dataset, load_dataset

BACKEND = Path(__file__).resolve().parent.parent
DATA_DIR = BACKEND.parent / "data" / "raw"


@pytest.fixture(scope="session")
def database_url() -> Iterator[str]:
    base = make_url(get_settings().database_url)
    name = f"twiggy_test_{uuid.uuid4().hex[:8]}"
    admin = create_engine(base, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f'CREATE DATABASE "{name}"'))
    yield base.set(database=name).render_as_string(hide_password=False)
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
