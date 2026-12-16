"""Add branch_ingredient_stocks table for branch-level stock balances and thresholds.

Revision ID: 0011_branch_inventory_balances
Revises: 0010_order_sales_integrity
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011_branch_inventory_balances"
down_revision: str | None = "0010_order_sales_integrity"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "branch_ingredient_stocks",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("restaurant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("branch_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("ingredient_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column(
            "current_stock",
            sa.Numeric(precision=18, scale=4),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column("low_stock_threshold", sa.Numeric(precision=18, scale=4), nullable=True),
        sa.Column("reorder_level", sa.Numeric(precision=18, scale=4), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint("current_stock >= 0", name="ck_branch_stock_nonnegative"),
        sa.CheckConstraint(
            "low_stock_threshold IS NULL OR low_stock_threshold >= 0",
            name="ck_branch_stock_threshold_nonnegative",
        ),
        sa.CheckConstraint(
            "reorder_level IS NULL OR reorder_level >= 0",
            name="ck_branch_stock_reorder_nonnegative",
        ),
        sa.ForeignKeyConstraint(
            ["restaurant_id", "branch_id"],
            ["branches.restaurant_id", "branches.id"],
            name="fk_branch_stock_branch_restaurant",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["restaurant_id", "ingredient_id"],
            ["ingredients.restaurant_id", "ingredients.id"],
            name="fk_branch_stock_ingredient_restaurant",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["restaurant_id"],
            ["restaurants.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "restaurant_id",
            "branch_id",
            "ingredient_id",
            name="uq_branch_ingredient_stock",
        ),
    )
    op.create_index(
        "ix_branch_ingredient_stocks_restaurant_branch",
        "branch_ingredient_stocks",
        ["restaurant_id", "branch_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_branch_ingredient_stocks_restaurant_branch",
        table_name="branch_ingredient_stocks",
    )
    op.drop_table("branch_ingredient_stocks")
