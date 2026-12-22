import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.domain.enums import Diet, TokenPurpose, UserKind
from app.models.base import Base, CreatedAt, Timestamp, UpdatedAt, UuidPk, enum_type


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        # Evaluation users have no login. Registered users must have both credentials.
        CheckConstraint(
            "kind = 'evaluation' OR (email IS NOT NULL AND password_hash IS NOT NULL)",
            name="registered_has_credentials",
        ),
        CheckConstraint("email = lower(email)", name="email_lowercase"),
    )

    id: Mapped[UuidPk]
    kind: Mapped[UserKind] = mapped_column(enum_type(UserKind, "user_kind"))
    email: Mapped[str | None] = mapped_column(String(320), unique=True)
    password_hash: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[CreatedAt]

    profile: Mapped["UserProfile"] = relationship(back_populates="user", passive_deletes=True)
    allergens: Mapped[list["UserAllergen"]] = relationship(passive_deletes=True)
    addresses: Mapped[list["Address"]] = relationship(passive_deletes=True)


class UserProfile(Base):
    __tablename__ = "user_profiles"
    __table_args__ = (CheckConstraint("default_budget > 0", name="budget_positive"),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    name: Mapped[str | None] = mapped_column(String(120))
    city: Mapped[str] = mapped_column(String(80))
    diet: Mapped[Diet] = mapped_column(enum_type(Diet, "diet"))
    default_budget: Mapped[int | None]
    updated_at: Mapped[UpdatedAt]

    user: Mapped[User] = relationship(back_populates="profile")


class UserAllergen(Base):
    """A declared allergen. Deliberately no foreign key to `allergens`: a user may declare one the
    menu data does not label, and that fact must be kept so it can be enforced."""

    __tablename__ = "user_allergens"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    code: Mapped[str] = mapped_column(String(60), primary_key=True)


class Address(Base):
    __tablename__ = "addresses"
    __table_args__ = (
        UniqueConstraint("id", "user_id"),  # target of the ownership foreign key
        CheckConstraint("lat BETWEEN -90 AND 90", name="lat_range"),
        CheckConstraint("lng BETWEEN -180 AND 180", name="lng_range"),
        Index(
            "uq_addresses_one_default_per_user",
            "user_id",
            unique=True,
            postgresql_where=text("is_default"),
        ),
    )

    id: Mapped[UuidPk]
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    label: Mapped[str] = mapped_column(String(40), default="Home")
    line1: Mapped[str] = mapped_column(String(255))
    city: Mapped[str] = mapped_column(String(80))
    lat: Mapped[float]
    lng: Mapped[float]
    # True when the person gave no coordinates and the city centre stands in for them.
    location_approximate: Mapped[bool] = mapped_column(server_default=text("false"))
    is_default: Mapped[bool] = mapped_column(default=False)
    # Removed addresses stay, because past confirmations refer to them.
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[CreatedAt]


class AuthToken(Base):
    """Only the SHA-256 digest of a 256-bit random token is stored, never the token."""

    __tablename__ = "auth_tokens"
    __table_args__ = (CheckConstraint("length(token_hash) = 64", name="hash_length"),)

    id: Mapped[UuidPk]
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    purpose: Mapped[TokenPurpose] = mapped_column(enum_type(TokenPurpose, "token_purpose"))
    expires_at: Mapped[Timestamp]
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[CreatedAt]
