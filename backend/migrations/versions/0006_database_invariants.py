"""Enforce tenant-safe recipes and database-level domain invariants.

Revision ID: 0006_database_invariants
Revises: 0005_waste_obs
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006_database_invariants"
down_revision: str | None = "0005_waste_obs"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM ingredients
                GROUP BY restaurant_id, lower(name)
                HAVING count(*) > 1
            ) OR EXISTS (
                SELECT 1 FROM menu_items
                GROUP BY restaurant_id, lower(name)
                HAVING count(*) > 1
            ) OR EXISTS (
                SELECT 1 FROM waste_daily_observations
                GROUP BY restaurant_id, business_date, lower(item_name)
                HAVING count(*) > 1
            ) THEN
                RAISE EXCEPTION 'Resolve case-insensitive duplicate names before migrating.';
            END IF;

            IF EXISTS (
                SELECT 1
                FROM recipe_ingredients AS recipe
                JOIN menu_items ON menu_items.id = recipe.menu_item_id
                JOIN ingredients ON ingredients.id = recipe.ingredient_id
                WHERE menu_items.restaurant_id <> ingredients.restaurant_id
            ) THEN
                RAISE EXCEPTION
                    'Resolve recipe ingredient references across restaurants before migrating.';
            END IF;
        END
        $$;
        """
    )

    op.add_column(
        "recipe_ingredients",
        sa.Column("restaurant_id", sa.Uuid(as_uuid=True), nullable=True),
    )
    op.execute(
        """
        UPDATE recipe_ingredients AS recipe
        SET restaurant_id = menu_items.restaurant_id
        FROM menu_items
        WHERE recipe.menu_item_id = menu_items.id
        """
    )
    op.alter_column("recipe_ingredients", "restaurant_id", nullable=False)

    op.create_unique_constraint(
        "uq_ingredients_restaurant_id_id",
        "ingredients",
        ["restaurant_id", "id"],
    )
    op.create_unique_constraint(
        "uq_menu_items_restaurant_id_id",
        "menu_items",
        ["restaurant_id", "id"],
    )
    op.create_foreign_key(
        "fk_recipe_menu_item_restaurant",
        "recipe_ingredients",
        "menu_items",
        ["restaurant_id", "menu_item_id"],
        ["restaurant_id", "id"],
        ondelete="CASCADE",
    )
    op.create_foreign_key(
        "fk_recipe_ingredient_restaurant",
        "recipe_ingredients",
        "ingredients",
        ["restaurant_id", "ingredient_id"],
        ["restaurant_id", "id"],
        ondelete="RESTRICT",
    )
    op.drop_constraint(
        "recipe_ingredients_menu_item_id_fkey",
        "recipe_ingredients",
        type_="foreignkey",
    )
    op.drop_constraint(
        "recipe_ingredients_ingredient_id_fkey",
        "recipe_ingredients",
        type_="foreignkey",
    )

    op.drop_constraint(
        "uq_ingredient_restaurant_name",
        "ingredients",
        type_="unique",
    )
    op.create_index(
        "uq_ingredient_restaurant_name_ci",
        "ingredients",
        ["restaurant_id", sa.text("lower(name)")],
        unique=True,
    )
    op.create_check_constraint(
        "ck_ingredient_name_not_blank",
        "ingredients",
        "length(trim(name)) > 0",
    )

    op.drop_constraint(
        "uq_menu_item_restaurant_name",
        "menu_items",
        type_="unique",
    )
    op.create_index(
        "uq_menu_item_restaurant_name_ci",
        "menu_items",
        ["restaurant_id", sa.text("lower(name)")],
        unique=True,
    )
    op.create_check_constraint(
        "ck_menu_item_name_not_blank",
        "menu_items",
        "length(trim(name)) > 0",
    )

    op.drop_constraint(
        "uq_waste_observation_restaurant_date_item",
        "waste_daily_observations",
        type_="unique",
    )
    op.create_index(
        "uq_waste_observation_restaurant_date_item_ci",
        "waste_daily_observations",
        ["restaurant_id", "business_date", sa.text("lower(item_name)")],
        unique=True,
    )
    op.create_check_constraint(
        "ck_waste_observation_item_name_not_blank",
        "waste_daily_observations",
        "length(trim(item_name)) > 0",
    )

    op.create_check_constraint(
        "ck_import_batch_row_count_positive",
        "import_batches",
        "row_count > 0",
    )
    op.create_check_constraint(
        "ck_sales_item_name_not_blank",
        "sales_lines",
        "length(trim(item_name)) > 0",
    )
    op.create_check_constraint(
        "ck_waste_item_name_not_blank",
        "waste_records",
        "length(trim(item_name)) > 0",
    )
    op.create_check_constraint(
        "ck_forecast_history_range",
        "forecast_runs",
        "history_start <= history_end",
    )
    op.create_check_constraint(
        "ck_forecast_horizon",
        "forecast_runs",
        "horizon_days BETWEEN 1 AND 14",
    )
    op.create_check_constraint(
        "ck_forecast_coverage",
        "forecast_runs",
        "coverage_days BETWEEN 0 AND 28",
    )
    op.create_check_constraint(
        "ck_forecast_status",
        "forecast_runs",
        "status IN ('ready', 'insufficient_data')",
    )
    op.create_check_constraint(
        "ck_forecast_expected_nonnegative",
        "forecast_points",
        "expected_quantity >= 0",
    )
    op.create_check_constraint(
        "ck_forecast_minimum_nonnegative",
        "forecast_points",
        "observed_minimum >= 0",
    )
    op.create_check_constraint(
        "ck_forecast_maximum_not_below_minimum",
        "forecast_points",
        "observed_maximum >= observed_minimum",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_forecast_maximum_not_below_minimum",
        "forecast_points",
        type_="check",
    )
    op.drop_constraint(
        "ck_forecast_minimum_nonnegative",
        "forecast_points",
        type_="check",
    )
    op.drop_constraint(
        "ck_forecast_expected_nonnegative",
        "forecast_points",
        type_="check",
    )
    op.drop_constraint("ck_forecast_status", "forecast_runs", type_="check")
    op.drop_constraint("ck_forecast_coverage", "forecast_runs", type_="check")
    op.drop_constraint("ck_forecast_horizon", "forecast_runs", type_="check")
    op.drop_constraint("ck_forecast_history_range", "forecast_runs", type_="check")
    op.drop_constraint("ck_waste_item_name_not_blank", "waste_records", type_="check")
    op.drop_constraint("ck_sales_item_name_not_blank", "sales_lines", type_="check")
    op.drop_constraint(
        "ck_import_batch_row_count_positive",
        "import_batches",
        type_="check",
    )

    op.drop_constraint(
        "ck_waste_observation_item_name_not_blank",
        "waste_daily_observations",
        type_="check",
    )
    op.drop_index(
        "uq_waste_observation_restaurant_date_item_ci",
        table_name="waste_daily_observations",
    )
    op.create_unique_constraint(
        "uq_waste_observation_restaurant_date_item",
        "waste_daily_observations",
        ["restaurant_id", "business_date", "item_name"],
    )

    op.drop_constraint("ck_menu_item_name_not_blank", "menu_items", type_="check")
    op.drop_index("uq_menu_item_restaurant_name_ci", table_name="menu_items")
    op.create_unique_constraint(
        "uq_menu_item_restaurant_name",
        "menu_items",
        ["restaurant_id", "name"],
    )

    op.drop_constraint("ck_ingredient_name_not_blank", "ingredients", type_="check")
    op.drop_index("uq_ingredient_restaurant_name_ci", table_name="ingredients")
    op.create_unique_constraint(
        "uq_ingredient_restaurant_name",
        "ingredients",
        ["restaurant_id", "name"],
    )

    op.drop_constraint("fk_recipe_ingredient_restaurant", "recipe_ingredients", type_="foreignkey")
    op.drop_constraint("fk_recipe_menu_item_restaurant", "recipe_ingredients", type_="foreignkey")
    op.create_foreign_key(
        "recipe_ingredients_menu_item_id_fkey",
        "recipe_ingredients",
        "menu_items",
        ["menu_item_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_foreign_key(
        "recipe_ingredients_ingredient_id_fkey",
        "recipe_ingredients",
        "ingredients",
        ["ingredient_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.drop_constraint("uq_menu_items_restaurant_id_id", "menu_items", type_="unique")
    op.drop_constraint("uq_ingredients_restaurant_id_id", "ingredients", type_="unique")
    op.drop_column("recipe_ingredients", "restaurant_id")
