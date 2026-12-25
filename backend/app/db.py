from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from app.config import get_settings


@lru_cache
def get_engine() -> Engine:
    url = get_settings().database_url
    # A pooler in front of the database may give each transaction another connection, where a
    # statement prepared earlier does not exist.
    options = {"prepare_threshold": None} if "-pooler." in url else {}
    return create_engine(url, pool_pre_ping=True, pool_size=10, connect_args=options)


@contextmanager
def transaction() -> Iterator[Session]:
    """One unit of work: commits on success, rolls everything back on any exception."""
    with Session(get_engine(), expire_on_commit=False) as session, session.begin():
        yield session
