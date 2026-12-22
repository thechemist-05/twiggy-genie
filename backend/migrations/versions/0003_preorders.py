"""preorders

Revision ID: 0003
Revises: 0002
"""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

OLD = ("PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED", "CANCELLED")


def _statuses(allowed: tuple[str, ...]) -> None:
    listed = ", ".join(f"'{s}'" for s in allowed)
    for table, name in (("orders", "order_status"), ("order_status_events", "event_status")):
        op.drop_constraint(op.f(f"ck_{table}_{name}"), table)
        op.create_check_constraint(op.f(f"ck_{table}_{name}"), table, f"status IN ({listed})")


def upgrade() -> None:
    _statuses(("SCHEDULED", *OLD))
    op.add_column("orders", sa.Column("scheduled_for", sa.DateTime(timezone=True)))
    op.add_column("orders", sa.Column("starts_at", sa.DateTime(timezone=True)))
    op.execute("UPDATE orders SET starts_at = placed_at")
    op.alter_column("orders", "starts_at", nullable=False)
    op.add_column("orders", sa.Column("status_reason", sa.String(length=300)))
    op.create_check_constraint(
        op.f("ck_orders_scheduled_has_a_time"),
        "orders",
        "status <> 'SCHEDULED' OR (scheduled_for IS NOT NULL AND next_transition_at IS NOT NULL)",
    )
    op.create_index(
        "ix_orders_restaurant_id_scheduled_for",
        "orders",
        ["restaurant_id", "scheduled_for"],
        postgresql_where=sa.text("scheduled_for IS NOT NULL"),
    )
    op.create_index(
        "ix_orders_kitchen",
        "orders",
        ["restaurant_id", "starts_at"],
        postgresql_where=sa.text("next_transition_at IS NOT NULL"),
    )
    op.add_column("carts", sa.Column("changing_order_id", sa.Uuid()))
    op.create_foreign_key(
        op.f("fk_carts_changing_order_id"),
        "carts",
        "orders",
        ["changing_order_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_table(
        "kitchen_keys",
        sa.Column("restaurant_id", sa.String(length=16), nullable=False),
        sa.Column("key_hash", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["restaurant_id"],
            ["restaurants.id"],
            name=op.f("fk_kitchen_keys_restaurant_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("restaurant_id", name=op.f("pk_kitchen_keys")),
        sa.UniqueConstraint("key_hash", name=op.f("uq_kitchen_keys_key_hash")),
    )


def downgrade() -> None:
    """The old schema cannot hold a waiting pre-order, so those are kept as cancelled."""
    op.drop_table("kitchen_keys")
    op.drop_constraint(op.f("fk_carts_changing_order_id"), "carts")
    op.drop_column("carts", "changing_order_id")
    op.drop_index("ix_orders_kitchen", table_name="orders")
    op.drop_index("ix_orders_restaurant_id_scheduled_for", table_name="orders")
    op.drop_constraint(op.f("ck_orders_scheduled_has_a_time"), "orders")
    op.execute(
        "UPDATE orders SET status = 'CANCELLED', next_transition_at = NULL "
        "WHERE status = 'SCHEDULED'"
    )
    op.execute("DELETE FROM order_status_events WHERE status = 'SCHEDULED'")
    op.drop_column("orders", "status_reason")
    op.drop_column("orders", "starts_at")
    op.drop_column("orders", "scheduled_for")
    _statuses(OLD)
