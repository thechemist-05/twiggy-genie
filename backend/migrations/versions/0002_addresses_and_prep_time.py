"""addresses_and_prep_time

Revision ID: 0002
Revises: 0001
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "addresses",
        sa.Column(
            "location_approximate", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
    )
    op.add_column("addresses", sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("orders", sa.Column("prep_minutes", sa.Integer(), nullable=False))
    # Autogenerate does not see check constraints, so these are written by hand.
    op.drop_constraint(op.f("ck_orders_eta_positive"), "orders")
    op.create_check_constraint(op.f("ck_orders_prep_positive"), "orders", "prep_minutes > 0")
    op.create_check_constraint(
        op.f("ck_orders_eta_covers_prep"), "orders", "eta_minutes >= prep_minutes"
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_orders_eta_covers_prep"), "orders")
    op.drop_constraint(op.f("ck_orders_prep_positive"), "orders")
    op.create_check_constraint(op.f("ck_orders_eta_positive"), "orders", "eta_minutes > 0")
    op.drop_column("orders", "prep_minutes")
    op.drop_column("addresses", "deleted_at")
    op.drop_column("addresses", "location_approximate")
