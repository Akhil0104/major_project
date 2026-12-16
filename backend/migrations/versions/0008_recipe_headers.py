"""Add recipe headers while preserving existing recipe lines.

Revision ID: 0008_recipe_headers
Revises: 0007_branches_menu_categories
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008_recipe_headers"
down_revision: str | None = "0007_branches_menu_categories"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "recipes",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("restaurant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("menu_item_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column(
            "yield_quantity",
            sa.Numeric(precision=18, scale=4),
            server_default="1",
            nullable=False,
        ),
        sa.Column(
            "yield_unit",
            sa.String(length=32),
            server_default="'portion'",
            nullable=False,
        ),
        sa.Column("instructions", sa.String(length=2000), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint("yield_quantity > 0", name="ck_recipe_yield_quantity_positive"),
        sa.CheckConstraint(
            "length(trim(yield_unit)) > 0",
            name="ck_recipe_yield_unit_not_blank",
        ),
        sa.ForeignKeyConstraint(
            ["restaurant_id", "menu_item_id"],
            ["menu_items.restaurant_id", "menu_items.id"],
            ondelete="CASCADE",
            name="fk_recipe_menu_item_restaurant",
        ),
        sa.UniqueConstraint(
            "restaurant_id",
            "menu_item_id",
            name="uq_recipe_restaurant_menu_item",
        ),
    )
    op.create_index("ix_recipes_menu_item_id", "recipes", ["menu_item_id"])
    op.create_index("ix_recipes_restaurant_id", "recipes", ["restaurant_id"])

    op.execute(
        """
        INSERT INTO recipes (id, restaurant_id, menu_item_id)
        SELECT gen_random_uuid(), restaurant_id, id
        FROM menu_items
        """
    )

    op.drop_constraint(
        "fk_recipe_menu_item_restaurant",
        "recipe_ingredients",
        type_="foreignkey",
    )
    op.create_foreign_key(
        "fk_recipe_ingredients_recipe",
        "recipe_ingredients",
        "recipes",
        ["restaurant_id", "menu_item_id"],
        ["restaurant_id", "menu_item_id"],
        ondelete="CASCADE",
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_recipe_ingredients_recipe",
        "recipe_ingredients",
        type_="foreignkey",
    )
    op.create_foreign_key(
        "fk_recipe_menu_item_restaurant",
        "recipe_ingredients",
        "menu_items",
        ["restaurant_id", "menu_item_id"],
        ["restaurant_id", "id"],
        ondelete="CASCADE",
    )
    op.drop_index("ix_recipes_restaurant_id", table_name="recipes")
    op.drop_index("ix_recipes_menu_item_id", table_name="recipes")
    op.drop_table("recipes")
