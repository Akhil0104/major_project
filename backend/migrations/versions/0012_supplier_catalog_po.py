"""Add supplier_ingredients catalog and purchase order approval fields.

Revision ID: 0012_supplier_catalog_po
Revises: 0011_branch_inventory_balances
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012_supplier_catalog_po"
down_revision: str | None = "0011_branch_inventory_balances"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "supplier_ingredients",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("restaurant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("supplier_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("ingredient_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("supplier_sku", sa.String(length=64), nullable=True),
        sa.Column("purchase_unit", sa.String(length=32), nullable=True),
        sa.Column("unit_price", sa.Numeric(precision=18, scale=4), nullable=False),
        sa.Column(
            "min_order_quantity",
            sa.Numeric(precision=18, scale=4),
            server_default=sa.text("1"),
            nullable=False,
        ),
        sa.Column(
            "lead_time_days",
            sa.Integer(),
            server_default=sa.text("1"),
            nullable=False,
        ),
        sa.Column(
            "is_preferred",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint("unit_price >= 0", name="ck_supplier_ingredient_price_nonnegative"),
        sa.CheckConstraint(
            "min_order_quantity > 0", name="ck_supplier_ingredient_moq_positive"
        ),
        sa.CheckConstraint(
            "lead_time_days >= 0", name="ck_supplier_ingredient_lead_time_nonnegative"
        ),
        sa.ForeignKeyConstraint(
            ["restaurant_id", "supplier_id"],
            ["suppliers.restaurant_id", "suppliers.id"],
            name="fk_supplier_ingredient_supplier_restaurant",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["restaurant_id", "ingredient_id"],
            ["ingredients.restaurant_id", "ingredients.id"],
            name="fk_supplier_ingredient_ingredient_restaurant",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["restaurant_id"],
            ["restaurants.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "restaurant_id",
            "supplier_id",
            "ingredient_id",
            name="uq_supplier_ingredient_restaurant_sup_ing",
        ),
    )
    op.create_index(
        "ix_supplier_ingredients_restaurant_ingredient",
        "supplier_ingredients",
        ["restaurant_id", "ingredient_id"],
        unique=False,
    )
    op.create_index(
        "ix_supplier_ingredients_restaurant_supplier",
        "supplier_ingredients",
        ["restaurant_id", "supplier_id"],
        unique=False,
    )

    op.add_column(
        "purchase_orders",
        sa.Column("approved_by_id", sa.Uuid(as_uuid=True), nullable=True),
    )
    op.add_column(
        "purchase_orders",
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "purchase_orders",
        sa.Column("rejection_reason", sa.String(length=500), nullable=True),
    )
    op.create_foreign_key(
        "fk_purchase_order_approved_by_user",
        "purchase_orders",
        "users",
        ["approved_by_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.drop_constraint("ck_purchase_order_status", "purchase_orders", type_="check")
    op.create_check_constraint(
        "ck_purchase_order_status",
        "purchase_orders",
        "status IN ('draft', 'approved', 'rejected', 'submitted', "
        "'partially_received', 'received', 'cancelled')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_purchase_order_status", "purchase_orders", type_="check")
    op.create_check_constraint(
        "ck_purchase_order_status",
        "purchase_orders",
        "status IN ('draft', 'submitted', 'partially_received', 'received', 'cancelled')",
    )
    op.drop_constraint(
        "fk_purchase_order_approved_by_user", "purchase_orders", type_="foreignkey"
    )
    op.drop_column("purchase_orders", "rejection_reason")
    op.drop_column("purchase_orders", "approved_at")
    op.drop_column("purchase_orders", "approved_by_id")

    op.drop_index(
        "ix_supplier_ingredients_restaurant_supplier",
        table_name="supplier_ingredients",
    )
    op.drop_index(
        "ix_supplier_ingredients_restaurant_ingredient",
        table_name="supplier_ingredients",
    )
    op.drop_table("supplier_ingredients")
