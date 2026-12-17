"""Add inventory_alerts table for automatic low-stock alert tracking.

Revision ID: 0018_inventory_alerts
Revises: 0017_membership_branch_scope
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0018_inventory_alerts"
down_revision: str | None = "0017_membership_branch_scope"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "inventory_alerts",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "restaurant_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("restaurants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "branch_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("branches.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "ingredient_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("ingredients.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("ingredient_name", sa.String(length=160), nullable=False),
        sa.Column("unit", sa.String(length=32), nullable=False),
        sa.Column("current_quantity", sa.Numeric(18, 4), nullable=False),
        sa.Column("alert_level", sa.String(length=32), nullable=False),
        sa.Column("severity", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default=sa.text("'open'")),
        sa.Column("is_read", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "triggered_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "alert_level IN ('LOW_STOCK_WARNING', 'CRITICAL_STOCK', 'OUT_OF_STOCK')",
            name="ck_inventory_alert_level",
        ),
        sa.CheckConstraint(
            "severity IN ('warning', 'critical')",
            name="ck_inventory_alert_severity",
        ),
        sa.CheckConstraint("status IN ('open', 'resolved')", name="ck_inventory_alert_status"),
        sa.CheckConstraint("current_quantity >= 0", name="ck_inventory_alert_qty_nonnegative"),
    )
    op.create_index("ix_inventory_alerts_restaurant_id", "inventory_alerts", ["restaurant_id"])
    op.create_index("ix_inventory_alerts_branch_id", "inventory_alerts", ["branch_id"])
    op.create_index("ix_inventory_alerts_ingredient_id", "inventory_alerts", ["ingredient_id"])
    op.create_index(
        "ix_inventory_alerts_restaurant_status",
        "inventory_alerts",
        ["restaurant_id", "status", "triggered_at"],
    )
    op.create_index(
        "ix_inventory_alerts_lookup",
        "inventory_alerts",
        ["restaurant_id", "branch_id", "ingredient_id", "status"],
    )


def downgrade() -> None:
    op.drop_index("ix_inventory_alerts_lookup", table_name="inventory_alerts")
    op.drop_index("ix_inventory_alerts_restaurant_status", table_name="inventory_alerts")
    op.drop_index("ix_inventory_alerts_ingredient_id", table_name="inventory_alerts")
    op.drop_index("ix_inventory_alerts_branch_id", table_name="inventory_alerts")
    op.drop_index("ix_inventory_alerts_restaurant_id", table_name="inventory_alerts")
    op.drop_table("inventory_alerts")
