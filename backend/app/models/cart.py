import uuid

from sqlalchemy import CheckConstraint, ForeignKey, ForeignKeyConstraint, Index, text
from sqlalchemy import UniqueConstraint as Unique
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.domain.enums import CartStatus
from app.models.base import Base, CreatedAt, UpdatedAt, UuidPk, enum_type


class Cart(Base):
    __tablename__ = "carts"
    __table_args__ = (
        Unique("id", "user_id"),
        Unique("id", "restaurant_id"),
        CheckConstraint("version >= 0", name="version_nonnegative"),
        Index(
            "uq_carts_one_active_per_user",
            "user_id",
            unique=True,
            postgresql_where=text("status = 'active'"),
        ),
    )

    id: Mapped[UuidPk]
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    restaurant_id: Mapped[str | None] = mapped_column(ForeignKey("restaurants.id"))
    status: Mapped[CartStatus] = mapped_column(
        enum_type(CartStatus, "cart_status"), default=CartStatus.ACTIVE
    )
    # Bumped by every change. A confirmation is only valid for the version it was issued against.
    version: Mapped[int] = mapped_column(default=0)
    # Set while the cart holds the dishes of a pre-order its owner is changing.
    changing_order_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("orders.id", ondelete="SET NULL", use_alter=True)
    )
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[UpdatedAt]

    items: Mapped[list["CartItem"]] = relationship(passive_deletes=True)


class CartItem(Base):
    """The two composite keys make a mixed-restaurant cart impossible to store: an item's
    restaurant must equal both its cart's restaurant and its dish's restaurant."""

    __tablename__ = "cart_items"
    __table_args__ = (
        ForeignKeyConstraint(
            ["cart_id", "restaurant_id"], ["carts.id", "carts.restaurant_id"], ondelete="CASCADE"
        ),
        ForeignKeyConstraint(["dish_id", "restaurant_id"], ["dishes.id", "dishes.restaurant_id"]),
        Unique("cart_id", "dish_id"),
        CheckConstraint("quantity BETWEEN 1 AND 50", name="quantity_range"),
    )

    id: Mapped[UuidPk]
    cart_id: Mapped[uuid.UUID]
    restaurant_id: Mapped[str]
    dish_id: Mapped[str]
    quantity: Mapped[int]
    created_at: Mapped[CreatedAt]
