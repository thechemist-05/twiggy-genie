from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from app.config import get_settings


@lru_cache
def get_engine() -> Engine:
    return create_engine(get_settings().database_url, pool_pre_ping=True, pool_size=10)


@contextmanager
def transaction() -> Iterator[Session]:
    """One unit of work: commits on success, rolls everything back on any exception."""
    with Session(get_engine(), expire_on_commit=False) as session, session.begin():
        yield session
