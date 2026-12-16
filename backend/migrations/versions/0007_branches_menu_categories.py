"""Add branches and menu categories.

Revision ID: 0007_branches_menu_categories
Revises: 0006_database_invariants
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007_branches_menu_categories"
down_revision: str | None = "0006_database_invariants"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "branches",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("restaurant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("timezone", sa.String(length=64), nullable=True),
        sa.Column("address", sa.String(length=320), nullable=True),
        sa.Column("phone", sa.String(length=32), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("length(trim(name)) > 0", name="ck_branch_name_not_blank"),
        sa.ForeignKeyConstraint(
            ["restaurant_id"],
            ["restaurants.id"],
            ondelete="CASCADE",
            name="fk_branch_restaurant",
        ),
        sa.UniqueConstraint("restaurant_id", "id", name="uq_branches_restaurant_id_id"),
    )
    op.create_index(
        "uq_branch_restaurant_name_ci",
        "branches",
        ["restaurant_id", sa.text("lower(name)")],
        unique=True,
    )

    op.create_table(
        "menu_categories",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("restaurant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=True),
        sa.Column("display_order", sa.Integer(), server_default="0", nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("length(trim(name)) > 0", name="ck_menu_category_name_not_blank"),
        sa.CheckConstraint(
            "display_order >= 0",
            name="ck_menu_category_display_order_nonnegative",
        ),
        sa.ForeignKeyConstraint(
            ["restaurant_id"],
            ["restaurants.id"],
            ondelete="CASCADE",
            name="fk_menu_category_restaurant",
        ),
        sa.UniqueConstraint(
            "restaurant_id",
            "id",
            name="uq_menu_categories_restaurant_id_id",
        ),
    )
    op.create_index(
        "uq_menu_category_restaurant_name_ci",
        "menu_categories",
        ["restaurant_id", sa.text("lower(name)")],
        unique=True,
    )

    op.add_column(
        "menu_items",
        sa.Column("category_id", sa.Uuid(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_menu_item_category_restaurant",
        "menu_items",
        "menu_categories",
        ["restaurant_id", "category_id"],
        ["restaurant_id", "id"],
        ondelete="RESTRICT",
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_menu_item_category_restaurant",
        "menu_items",
        type_="foreignkey",
    )
    op.drop_column("menu_items", "category_id")
    op.drop_index("uq_menu_category_restaurant_name_ci", table_name="menu_categories")
    op.drop_table("menu_categories")
    op.drop_index("uq_branch_restaurant_name_ci", table_name="branches")
    op.drop_table("branches")
