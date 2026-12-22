import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.domain.enums import ConfirmationStage, OrderStatus
from app.models.base import Base, CreatedAt, Timestamp, UpdatedAt, UuidPk, enum_type


class OrderConfirmation(Base):
    """Issued by preview_order and consumed by place_order. Bound by foreign key to a cart and an
    address that belong to the same user."""

    __tablename__ = "order_confirmations"
    __table_args__ = (
        UniqueConstraint("id", "user_id"),
        ForeignKeyConstraint(
            ["cart_id", "user_id"], ["carts.id", "carts.user_id"], ondelete="CASCADE"
        ),
        ForeignKeyConstraint(["address_id", "user_id"], ["addresses.id", "addresses.user_id"]),
        CheckConstraint("total > 0", name="total_positive"),
        CheckConstraint("expires_at > created_at", name="expiry_after_creation"),
        CheckConstraint(
            "(stage = 'high_value') = (parent_id IS NOT NULL)", name="high_value_has_parent"
        ),
        Index("ix_order_confirmations_cart_id", "cart_id"),
    )

    id: Mapped[UuidPk]
    code_hash: Mapped[str] = mapped_column(String(64), unique=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    cart_id: Mapped[uuid.UUID]
    address_id: Mapped[uuid.UUID]
    stage: Mapped[ConfirmationStage] = mapped_column(
        enum_type(ConfirmationStage, "confirmation_stage")
    )
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("order_confirmations.id"), unique=True
    )
    cart_version: Mapped[int]
    cart_fingerprint: Mapped[str] = mapped_column(String(64))
    snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB)  # exactly what the user was shown
    total: Mapped[int]
    expires_at: Mapped[Timestamp]
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    invalidated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[CreatedAt]


class Order(Base):
    """confirmation_id is NOT NULL and UNIQUE, so the database itself refuses an order without a
    confirmation, a replayed confirmation, or one issued to another user."""

    __tablename__ = "orders"
    __table_args__ = (
        ForeignKeyConstraint(
            ["confirmation_id", "user_id"],
            ["order_confirmations.id", "order_confirmations.user_id"],
        ),
        UniqueConstraint("confirmation_id"),
        CheckConstraint("subtotal > 0", name="subtotal_positive"),
        CheckConstraint("charges_total >= 0", name="charges_nonnegative"),
        CheckConstraint("total = subtotal + charges_total", name="total_adds_up"),
        CheckConstraint("prep_minutes > 0", name="prep_positive"),
        CheckConstraint("eta_minutes >= prep_minutes", name="eta_covers_prep"),
        CheckConstraint(
            "status <> 'SCHEDULED' OR "
            "(scheduled_for IS NOT NULL AND next_transition_at IS NOT NULL)",
            name="scheduled_has_a_time",
        ),
        Index(
            "ix_orders_restaurant_id_scheduled_for",
            "restaurant_id",
            "scheduled_for",
            postgresql_where=text("scheduled_for IS NOT NULL"),
        ),
        Index(
            "ix_orders_kitchen",
            "restaurant_id",
            "starts_at",
            postgresql_where=text("next_transition_at IS NOT NULL"),
        ),
        Index("ix_orders_user_id_placed_at", "user_id", "placed_at"),
        Index(
            "ix_orders_due_transition",
            "next_transition_at",
            postgresql_where=text("next_transition_at IS NOT NULL"),
        ),
    )

    id: Mapped[UuidPk]
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    restaurant_id: Mapped[str] = mapped_column(ForeignKey("restaurants.id"))
    confirmation_id: Mapped[uuid.UUID]
    status: Mapped[OrderStatus] = mapped_column(
        enum_type(OrderStatus, "order_status"), default=OrderStatus.PLACED
    )
    delivery_address: Mapped[dict[str, Any]] = mapped_column(JSONB)  # copy taken at order time
    subtotal: Mapped[int]
    charges: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, server_default=text("'[]'"))
    charges_total: Mapped[int] = mapped_column(server_default=text("0"))
    total: Mapped[int]
    prep_minutes: Mapped[int]
    eta_minutes: Mapped[int]
    placed_at: Mapped[CreatedAt]
    # The delivery time the customer chose. Set for pre-orders only.
    scheduled_for: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # What the timetable counts from: placement, or for a pre-order the start of cooking.
    starts_at: Mapped[Timestamp]
    status_reason: Mapped[str | None] = mapped_column(String(300))  # why we cancelled it, if we did
    updated_at: Mapped[UpdatedAt]
    # Polled by the order-status service. NULL once the order is delivered or cancelled.
    next_transition_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    items: Mapped[list["OrderItem"]] = relationship(
        passive_deletes=True, cascade="all, delete-orphan"
    )
    events: Mapped[list["OrderStatusEvent"]] = relationship(
        order_by="OrderStatusEvent.id", passive_deletes=True
    )


class OrderItem(Base):
    """Name and price are copied, so later menu changes do not rewrite order history."""

    __tablename__ = "order_items"
    __table_args__ = (
        UniqueConstraint("order_id", "dish_id"),
        CheckConstraint("quantity BETWEEN 1 AND 50", name="quantity_range"),
        CheckConstraint("unit_price > 0", name="price_positive"),
    )

    id: Mapped[UuidPk]
    order_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"))
    dish_id: Mapped[str] = mapped_column(ForeignKey("dishes.id"))
    dish_name: Mapped[str] = mapped_column(String(160))
    unit_price: Mapped[int]
    quantity: Mapped[int]


class OrderStatusEvent(Base):
    __tablename__ = "order_status_events"
    # One event per status: a repeated or concurrent transition cannot be recorded twice.
    __table_args__ = (UniqueConstraint("order_id", "status"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"))
    status: Mapped[OrderStatus] = mapped_column(enum_type(OrderStatus, "event_status"))
    at: Mapped[CreatedAt]
