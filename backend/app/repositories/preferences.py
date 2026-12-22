import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.domain.enums import PreferenceSource
from app.models import UserPreference


def all_for(session: Session, user_id: uuid.UUID) -> dict[str, dict[str, Any]]:
    rows = session.scalars(select(UserPreference).where(UserPreference.user_id == user_id))
    return {row.key: row.value for row in rows}


def put(
    session: Session, user_id: uuid.UUID, key: str, value: dict[str, Any], now: datetime
) -> None:
    fields = {"value": value, "source": PreferenceSource.STATED, "updated_at": now}
    session.execute(
        insert(UserPreference)
        .values(id=uuid.uuid4(), user_id=user_id, key=key, **fields)
        .on_conflict_do_update(index_elements=["user_id", "key"], set_=fields)
    )


def remove(session: Session, user_id: uuid.UUID, prefix: str) -> None:
    session.execute(
        delete(UserPreference).where(
            UserPreference.user_id == user_id, UserPreference.key.startswith(prefix)
        )
    )
