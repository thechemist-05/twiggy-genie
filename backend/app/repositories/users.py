import uuid
from datetime import datetime

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session, joinedload

from app.models import Address, AuthToken, User, UserAllergen, UserProfile


def by_email(session: Session, email: str) -> User | None:
    return session.scalar(select(User).where(User.email == email))


def token_and_profile(
    session: Session, token_hash: str, now: datetime
) -> tuple[AuthToken, UserProfile] | None:
    row = session.execute(
        select(AuthToken, UserProfile)
        .join(UserProfile, UserProfile.user_id == AuthToken.user_id)
        .where(
            AuthToken.token_hash == token_hash,
            AuthToken.revoked_at.is_(None),
            AuthToken.expires_at > now,
        )
    ).one_or_none()
    return (row[0], row[1]) if row else None


def revoke_token(session: Session, token_id: uuid.UUID, now: datetime) -> None:
    session.execute(update(AuthToken).where(AuthToken.id == token_id).values(revoked_at=now))


def profile(session: Session, user_id: uuid.UUID) -> UserProfile:
    return session.scalars(
        select(UserProfile)
        .where(UserProfile.user_id == user_id)
        .options(joinedload(UserProfile.user))
    ).one()


def allergens(session: Session, user_id: uuid.UUID) -> list[str]:
    statement = select(UserAllergen.code).where(UserAllergen.user_id == user_id)
    return sorted(session.scalars(statement))


def replace_allergens(session: Session, user_id: uuid.UUID, codes: list[str]) -> None:
    session.execute(delete(UserAllergen).where(UserAllergen.user_id == user_id))
    session.add_all(UserAllergen(user_id=user_id, code=code) for code in codes)


def lock(session: Session, user_id: uuid.UUID) -> None:
    session.execute(select(User.id).where(User.id == user_id).with_for_update())


def addresses(session: Session, user_id: uuid.UUID) -> list[Address]:
    statement = (
        select(Address)
        .where(Address.user_id == user_id, Address.deleted_at.is_(None))
        .order_by(Address.is_default.desc(), Address.created_at, Address.id)
    )
    return list(session.scalars(statement))


def address(session: Session, user_id: uuid.UUID, address_id: uuid.UUID) -> Address | None:
    return session.scalar(
        select(Address).where(
            Address.id == address_id, Address.user_id == user_id, Address.deleted_at.is_(None)
        )
    )


def default_address(session: Session, user_id: uuid.UUID) -> Address | None:
    return session.scalar(
        select(Address).where(
            Address.user_id == user_id, Address.is_default, Address.deleted_at.is_(None)
        )
    )


def clear_default(session: Session, user_id: uuid.UUID) -> None:
    session.execute(
        update(Address)
        .where(Address.user_id == user_id, Address.is_default)
        .values(is_default=False)
    )
