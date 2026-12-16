"""Add operational, financial, and audit models.

Revision ID: 0009_restaurant_operations
Revises: 0008_recipe_headers
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009_restaurant_operations"
down_revision: str | None = "0008_recipe_headers"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "roles",
        sa.Column("key", sa.String(length=16), primary_key=True, nullable=False),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("description", sa.String(length=255), nullable=True),
        sa.Column(
            "permissions",
            sa.JSON(),
            server_default=sa.text("'[]'"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint("length(trim(key)) > 0", name="ck_role_key_not_blank"),
        sa.CheckConstraint("length(trim(name)) > 0", name="ck_role_name_not_blank"),
        sa.UniqueConstraint("name", name="uq_roles_name"),
    )
    op.execute(
        """
        INSERT INTO roles (key, name, permissions)
        VALUES
            ('owner', 'Owner', '[]'),
            ('manager', 'Manager', '[]'),
            ('analyst', 'Analyst', '[]')
        """
    )
    op.create_foreign_key(
        "fk_membership_role",
        "restaurant_memberships",
        "roles",
        ["role"],
        ["key"],
        ondelete="RESTRICT",
    )

    for table_name in ("users", "restaurants", "branches", "ingredients", "menu_items"):
        if table_name in {"ingredients", "menu_items"}:
            op.add_column(
                table_name,
                sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
            )
        op.add_column(
            table_name,
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        )

    op.add_column(
        "restaurant_memberships",
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )
    op.add_column(
        "restaurant_memberships",
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )
    op.add_column("sales_lines", sa.Column("branch_id", sa.Uuid(as_uuid=True), nullable=True))
    op.add_column("waste_records", sa.Column("branch_id", sa.Uuid(as_uuid=True), nullable=True))
    op.add_column(
        "waste_records",
        sa.Column("ingredient_id", sa.Uuid(as_uuid=True), nullable=True),
    )
    op.add_column(
        "waste_records",
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )
    op.create_unique_constraint(
        "uq_waste_records_restaurant_id_id",
        "waste_records",
        ["restaurant_id", "id"],
    )
    op.add_column(
        "waste_daily_observations",
        sa.Column("branch_id", sa.Uuid(as_uuid=True), nullable=True),
    )
    op.add_column("forecast_runs", sa.Column("branch_id", sa.Uuid(as_uuid=True), nullable=True))
    op.add_column(
        "menu_categories",
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )
    op.add_column(
        "recipes",
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )

    op.create_foreign_key(
        "fk_sales_line_branch_restaurant",
        "sales_lines",
        "branches",
        ["restaurant_id", "branch_id"],
        ["restaurant_id", "id"],
        ondelete="RESTRICT",
    )
    op.create_index(
        "ix_sales_lines_restaurant_branch_date",
        "sales_lines",
        ["restaurant_id", "branch_id", "business_date"],
    )
    op.create_foreign_key(
        "fk_waste_record_branch_restaurant",
        "waste_records",
        "branches",
        ["restaurant_id", "branch_id"],
        ["restaurant_id", "id"],
        ondelete="RESTRICT",
    )
    op.create_foreign_key(
        "fk_waste_record_ingredient_restaurant",
        "waste_records",
        "ingredients",
        ["restaurant_id", "ingredient_id"],
        ["restaurant_id", "id"],
        ondelete="RESTRICT",
    )
    op.create_index(
        "ix_waste_records_restaurant_date",
        "waste_records",
        ["restaurant_id", "business_date"],
    )

    op.drop_index(
        "uq_waste_observation_restaurant_date_item_ci",
        table_name="waste_daily_observations",
    )
    op.create_foreign_key(
        "fk_waste_observation_branch_restaurant",
        "waste_daily_observations",
        "branches",
        ["restaurant_id", "branch_id"],
        ["restaurant_id", "id"],
        ondelete="RESTRICT",
    )
    op.create_index(
        "uq_waste_observation_restaurant_date_item_global_ci",
        "waste_daily_observations",
        ["restaurant_id", "business_date", sa.text("lower(item_name)")],
        unique=True,
        postgresql_where=sa.text("branch_id IS NULL"),
    )
    op.create_index(
        "uq_waste_observation_restaurant_branch_date_item_ci",
        "waste_daily_observations",
        [
            "restaurant_id",
            "branch_id",
            "business_date",
            sa.text("lower(item_name)"),
        ],
        unique=True,
        postgresql_where=sa.text("branch_id IS NOT NULL"),
    )
    op.create_foreign_key(
        "fk_forecast_run_branch_restaurant",
        "forecast_runs",
        "branches",
        ["restaurant_id", "branch_id"],
        ["restaurant_id", "id"],
        ondelete="RESTRICT",
    )
    op.create_index(
        "ix_forecast_runs_restaurant_branch_created",
        "forecast_runs",
        ["restaurant_id", "branch_id", "created_at"],
    )

    op.create_table(
        "customers",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("restaurant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=True),
        sa.Column("phone", sa.String(length=32), nullable=True),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.CheckConstraint("length(trim(name)) > 0", name="ck_customer_name_not_blank"),
        sa.ForeignKeyConstraint(
            ["restaurant_id"],
            ["restaurants.id"],
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("restaurant_id", "id", name="uq_customers_restaurant_id_id"),
    )
    op.create_index(
        "uq_customer_restaurant_email_ci",
        "customers",
        ["restaurant_id", sa.text("lower(email)")],
        unique=True,
        postgresql_where=sa.text("email IS NOT NULL"),
    )
    op.create_index(
        "ix_customers_restaurant_created_at",
        "customers",
        ["restaurant_id", "created_at"],
    )

    op.create_table(
        "orders",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("restaurant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("branch_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("created_by_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("order_number", sa.String(length=40), nullable=True),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("source", sa.String(length=16), nullable=False),
        sa.Column("business_date", sa.Date(), nullable=False),
        sa.Column(
            "ordered_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.CheckConstraint("status IN ('open', 'completed', 'cancelled')", name="ck_order_status"),
        sa.CheckConstraint("source IN ('pos', 'online', 'manual')", name="ck_order_source"),
        sa.CheckConstraint("length(currency) = 3", name="ck_order_currency_length"),
        sa.CheckConstraint(
            "(status = 'completed' AND completed_at IS NOT NULL) "
            "OR (status <> 'completed' AND completed_at IS NULL)",
            name="ck_order_completion_timestamp",
        ),
        sa.ForeignKeyConstraint(
            ["restaurant_id"],
            ["restaurants.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_id"],
            ["users.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["restaurant_id", "branch_id"],
            ["branches.restaurant_id", "branches.id"],
            ondelete="RESTRICT",
            name="fk_order_branch_restaurant",
        ),
        sa.ForeignKeyConstraint(
            ["restaurant_id", "customer_id"],
            ["customers.restaurant_id", "customers.id"],
            ondelete="RESTRICT",
            name="fk_order_customer_restaurant",
        ),
        sa.UniqueConstraint("restaurant_id", "id", name="uq_orders_restaurant_id_id"),
        sa.UniqueConstraint(
            "restaurant_id",
            "branch_id",
            "order_number",
            name="uq_orders_branch_order_number",
        ),
    )
    op.create_index(
        "ix_orders_restaurant_business_date",
        "orders",
        ["restaurant_id", "business_date"],
    )
    op.create_index("ix_orders_branch_business_date", "orders", ["branch_id", "business_date"])
    op.create_index(
        "ix_orders_restaurant_status_created",
        "orders",
        ["restaurant_id", "status", "created_at"],
    )

    op.create_table(
        "order_items",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("restaurant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("order_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("menu_item_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("item_name", sa.String(length=160), nullable=False),
        sa.Column("quantity", sa.Numeric(precision=18, scale=4), nullable=False),
        sa.Column("unit_price", sa.Numeric(precision=18, scale=4), nullable=False),
        sa.Column(
            "discount_amount",
            sa.Numeric(precision=18, scale=4),
            server_default="0",
            nullable=False,
        ),
        sa.Column(
            "tax_amount",
            sa.Numeric(precision=18, scale=4),
            server_default="0",
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint("quantity > 0", name="ck_order_item_quantity_positive"),
        sa.CheckConstraint("unit_price >= 0", name="ck_order_item_unit_price_nonnegative"),
        sa.CheckConstraint("discount_amount >= 0", name="ck_order_item_discount_nonnegative"),
        sa.CheckConstraint("tax_amount >= 0", name="ck_order_item_tax_nonnegative"),
        sa.CheckConstraint("length(trim(item_name)) > 0", name="ck_order_item_name_not_blank"),
        sa.ForeignKeyConstraint(
            ["restaurant_id", "order_id"],
            ["orders.restaurant_id", "orders.id"],
            ondelete="RESTRICT",
            name="fk_order_item_order_restaurant",
        ),
        sa.ForeignKeyConstraint(
            ["restaurant_id", "menu_item_id"],
            ["menu_items.restaurant_id", "menu_items.id"],
            ondelete="RESTRICT",
            name="fk_order_item_menu_item_restaurant",
        ),
        sa.UniqueConstraint("restaurant_id", "id", name="uq_order_items_restaurant_id_id"),
    )
    op.create_index("ix_order_items_order_id", "order_items", ["order_id"])
    op.create_index(
        "ix_order_items_restaurant_menu_item",
        "order_items",
        ["restaurant_id", "menu_item_id"],
    )

    op.create_table(
        "suppliers",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("restaurant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=True),
        sa.Column("phone", sa.String(length=32), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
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
        sa.CheckConstraint("length(trim(name)) > 0", name="ck_supplier_name_not_blank"),
        sa.ForeignKeyConstraint(
            ["restaurant_id"],
            ["restaurants.id"],
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("restaurant_id", "id", name="uq_suppliers_restaurant_id_id"),
    )
    op.create_index(
        "uq_supplier_restaurant_name_ci",
        "suppliers",
        ["restaurant_id", sa.text("lower(name)")],
        unique=True,
    )

    op.create_table(
        "purchase_orders",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("restaurant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("branch_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("supplier_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("created_by_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column(
            "ordered_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("expected_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.String(length=1000), nullable=True),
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
        sa.CheckConstraint(
            "status IN ('draft', 'submitted', 'partially_received', 'received', 'cancelled')",
            name="ck_purchase_order_status",
        ),
        sa.CheckConstraint("length(currency) = 3", name="ck_purchase_order_currency_length"),
        sa.ForeignKeyConstraint(
            ["restaurant_id"],
            ["restaurants.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_id"],
            ["users.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["restaurant_id", "branch_id"],
            ["branches.restaurant_id", "branches.id"],
            ondelete="RESTRICT",
            name="fk_purchase_order_branch_restaurant",
        ),
        sa.ForeignKeyConstraint(
            ["restaurant_id", "supplier_id"],
            ["suppliers.restaurant_id", "suppliers.id"],
            ondelete="RESTRICT",
            name="fk_purchase_order_supplier_restaurant",
        ),
        sa.UniqueConstraint(
            "restaurant_id",
            "id",
            name="uq_purchase_orders_restaurant_id_id",
        ),
    )
    op.create_index(
        "ix_purchase_orders_restaurant_ordered",
        "purchase_orders",
        ["restaurant_id", "ordered_at"],
    )
    op.create_index(
        "ix_purchase_orders_branch_status",
        "purchase_orders",
        ["branch_id", "status"],
    )

    op.create_table(
        "purchase_order_items",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("restaurant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("purchase_order_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("ingredient_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("quantity_ordered", sa.Numeric(precision=18, scale=4), nullable=False),
        sa.Column("unit_cost", sa.Numeric(precision=18, scale=4), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "quantity_ordered > 0",
            name="ck_purchase_order_item_quantity_positive",
        ),
        sa.CheckConstraint("unit_cost >= 0", name="ck_purchase_order_item_cost_nonnegative"),
        sa.ForeignKeyConstraint(
            ["restaurant_id", "purchase_order_id"],
            ["purchase_orders.restaurant_id", "purchase_orders.id"],
            ondelete="RESTRICT",
            name="fk_purchase_order_item_order_restaurant",
        ),
        sa.ForeignKeyConstraint(
            ["restaurant_id", "ingredient_id"],
            ["ingredients.restaurant_id", "ingredients.id"],
            ondelete="RESTRICT",
            name="fk_purchase_order_item_ingredient_restaurant",
        ),
        sa.UniqueConstraint(
            "restaurant_id",
            "id",
            "ingredient_id",
            name="uq_purchase_order_items_restaurant_id_ingredient",
        ),
    )
    op.create_index(
        "ix_purchase_order_items_order_id",
        "purchase_order_items",
        ["purchase_order_id"],
    )

    op.create_table(
        "inventory_transactions",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("restaurant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("branch_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("ingredient_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("recorded_by_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("purchase_order_item_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("order_item_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("waste_record_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("transfer_group_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("movement_type", sa.String(length=24), nullable=False),
        sa.Column("quantity_delta", sa.Numeric(precision=18, scale=4), nullable=False),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("note", sa.String(length=500), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "movement_type IN "
            "('purchase_receipt', 'sale_deduction', 'waste', 'adjustment', "
            "'transfer_in', 'transfer_out', 'return')",
            name="ck_inventory_transaction_type",
        ),
        sa.CheckConstraint("quantity_delta <> 0", name="ck_inventory_transaction_nonzero"),
        sa.CheckConstraint(
            "(movement_type = 'purchase_receipt' AND quantity_delta > 0 "
            "AND purchase_order_item_id IS NOT NULL AND order_item_id IS NULL "
            "AND waste_record_id IS NULL) OR "
            "(movement_type = 'sale_deduction' AND quantity_delta < 0 "
            "AND order_item_id IS NOT NULL AND purchase_order_item_id IS NULL "
            "AND waste_record_id IS NULL) OR "
            "(movement_type = 'waste' AND quantity_delta < 0 "
            "AND waste_record_id IS NOT NULL AND purchase_order_item_id IS NULL "
            "AND order_item_id IS NULL) OR "
            "(movement_type = 'return' AND quantity_delta > 0 "
            "AND order_item_id IS NOT NULL AND purchase_order_item_id IS NULL "
            "AND waste_record_id IS NULL) OR "
            "(movement_type = 'adjustment' AND purchase_order_item_id IS NULL "
            "AND order_item_id IS NULL AND waste_record_id IS NULL) OR "
            "(movement_type IN ('transfer_in', 'transfer_out') "
            "AND transfer_group_id IS NOT NULL AND purchase_order_item_id IS NULL "
            "AND order_item_id IS NULL AND waste_record_id IS NULL)",
            name="ck_inventory_transaction_source_type",
        ),
        sa.ForeignKeyConstraint(
            ["restaurant_id"],
            ["restaurants.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["recorded_by_id"],
            ["users.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["restaurant_id", "branch_id"],
            ["branches.restaurant_id", "branches.id"],
            ondelete="RESTRICT",
            name="fk_inventory_transaction_branch_restaurant",
        ),
        sa.ForeignKeyConstraint(
            ["restaurant_id", "ingredient_id"],
            ["ingredients.restaurant_id", "ingredients.id"],
            ondelete="RESTRICT",
            name="fk_inventory_transaction_ingredient_restaurant",
        ),
        sa.ForeignKeyConstraint(
            ["restaurant_id", "purchase_order_item_id", "ingredient_id"],
            [
                "purchase_order_items.restaurant_id",
                "purchase_order_items.id",
                "purchase_order_items.ingredient_id",
            ],
            ondelete="RESTRICT",
            name="fk_inventory_transaction_purchase_item_ingredient",
        ),
        sa.ForeignKeyConstraint(
            ["restaurant_id", "order_item_id"],
            ["order_items.restaurant_id", "order_items.id"],
            ondelete="RESTRICT",
            name="fk_inventory_transaction_order_item_restaurant",
        ),
        sa.ForeignKeyConstraint(
            ["restaurant_id", "waste_record_id"],
            ["waste_records.restaurant_id", "waste_records.id"],
            ondelete="RESTRICT",
            name="fk_inventory_transaction_waste_restaurant",
        ),
        sa.UniqueConstraint(
            "restaurant_id",
            "id",
            name="uq_inventory_transactions_restaurant_id_id",
        ),
    )
    op.create_index(
        "ix_inventory_transactions_branch_ingredient_time",
        "inventory_transactions",
        ["branch_id", "ingredient_id", "occurred_at"],
    )
    op.create_index(
        "ix_inventory_transactions_restaurant_time",
        "inventory_transactions",
        ["restaurant_id", "occurred_at"],
    )
    op.create_index(
        "uq_inventory_sale_deduction_per_order_item_ingredient",
        "inventory_transactions",
        ["restaurant_id", "order_item_id", "ingredient_id"],
        unique=True,
        postgresql_where=sa.text("movement_type = 'sale_deduction'"),
    )

    op.create_table(
        "expenses",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("restaurant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("branch_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("created_by_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("category", sa.String(length=80), nullable=False),
        sa.Column("amount", sa.Numeric(precision=18, scale=4), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("expense_date", sa.Date(), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=True),
        sa.Column("receipt_reference", sa.String(length=255), nullable=True),
        sa.Column("voided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint("amount > 0", name="ck_expense_amount_positive"),
        sa.CheckConstraint("length(trim(category)) > 0", name="ck_expense_category_not_blank"),
        sa.CheckConstraint("length(currency) = 3", name="ck_expense_currency_length"),
        sa.ForeignKeyConstraint(
            ["restaurant_id"],
            ["restaurants.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_id"],
            ["users.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["restaurant_id", "branch_id"],
            ["branches.restaurant_id", "branches.id"],
            ondelete="RESTRICT",
            name="fk_expense_branch_restaurant",
        ),
        sa.UniqueConstraint("restaurant_id", "id", name="uq_expenses_restaurant_id_id"),
    )
    op.create_index("ix_expenses_restaurant_date", "expenses", ["restaurant_id", "expense_date"])
    op.create_index("ix_expenses_branch_date", "expenses", ["branch_id", "expense_date"])

    op.create_table(
        "audit_records",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("restaurant_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("actor_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("actor_email_snapshot", sa.String(length=320), nullable=True),
        sa.Column("entity_type", sa.String(length=80), nullable=False),
        sa.Column("entity_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("action", sa.String(length=16), nullable=False),
        sa.Column("changes", sa.JSON(), nullable=True),
        sa.Column("request_id", sa.String(length=64), nullable=True),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint("length(trim(action)) > 0", name="ck_audit_action_not_blank"),
        sa.CheckConstraint(
            "length(trim(entity_type)) > 0",
            name="ck_audit_entity_type_not_blank",
        ),
        sa.ForeignKeyConstraint(
            ["restaurant_id"],
            ["restaurants.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["users.id"],
            ondelete="SET NULL",
        ),
    )
    op.create_index(
        "ix_audit_records_restaurant_time",
        "audit_records",
        ["restaurant_id", "occurred_at"],
    )
    op.create_index(
        "ix_audit_records_entity",
        "audit_records",
        ["entity_type", "entity_id"],
    )
    op.create_index(
        "ix_audit_records_actor_time",
        "audit_records",
        ["actor_id", "occurred_at"],
    )


def downgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM customers)
                OR EXISTS (SELECT 1 FROM orders)
                OR EXISTS (SELECT 1 FROM order_items)
                OR EXISTS (SELECT 1 FROM suppliers)
                OR EXISTS (SELECT 1 FROM purchase_orders)
                OR EXISTS (SELECT 1 FROM purchase_order_items)
                OR EXISTS (SELECT 1 FROM inventory_transactions)
                OR EXISTS (SELECT 1 FROM expenses)
                OR EXISTS (SELECT 1 FROM audit_records)
                OR EXISTS (SELECT 1 FROM sales_lines WHERE branch_id IS NOT NULL)
                OR EXISTS (
                    SELECT 1 FROM waste_records
                    WHERE branch_id IS NOT NULL OR ingredient_id IS NOT NULL
                )
                OR EXISTS (
                    SELECT 1 FROM waste_daily_observations WHERE branch_id IS NOT NULL
                )
                OR EXISTS (SELECT 1 FROM forecast_runs WHERE branch_id IS NOT NULL)
                OR EXISTS (SELECT 1 FROM roles WHERE key NOT IN ('owner', 'manager', 'analyst'))
            THEN
                RAISE EXCEPTION 'Downgrade blocked: data exists; export it before rollback.';
            END IF;
        END
        $$;
        """
    )

    op.drop_index("ix_audit_records_actor_time", table_name="audit_records")
    op.drop_index("ix_audit_records_entity", table_name="audit_records")
    op.drop_index("ix_audit_records_restaurant_time", table_name="audit_records")
    op.drop_table("audit_records")

    op.drop_index("ix_expenses_branch_date", table_name="expenses")
    op.drop_index("ix_expenses_restaurant_date", table_name="expenses")
    op.drop_table("expenses")

    op.drop_index(
        "uq_inventory_sale_deduction_per_order_item_ingredient",
        table_name="inventory_transactions",
    )
    op.drop_index(
        "ix_inventory_transactions_restaurant_time",
        table_name="inventory_transactions",
    )
    op.drop_index(
        "ix_inventory_transactions_branch_ingredient_time",
        table_name="inventory_transactions",
    )
    op.drop_table("inventory_transactions")

    op.drop_index("ix_purchase_order_items_order_id", table_name="purchase_order_items")
    op.drop_table("purchase_order_items")
    op.drop_index("ix_purchase_orders_branch_status", table_name="purchase_orders")
    op.drop_index("ix_purchase_orders_restaurant_ordered", table_name="purchase_orders")
    op.drop_table("purchase_orders")
    op.drop_index("uq_supplier_restaurant_name_ci", table_name="suppliers")
    op.drop_table("suppliers")

    op.drop_index("ix_order_items_restaurant_menu_item", table_name="order_items")
    op.drop_index("ix_order_items_order_id", table_name="order_items")
    op.drop_table("order_items")
    op.drop_index("ix_orders_restaurant_status_created", table_name="orders")
    op.drop_index("ix_orders_branch_business_date", table_name="orders")
    op.drop_index("ix_orders_restaurant_business_date", table_name="orders")
    op.drop_table("orders")
    op.drop_index("ix_customers_restaurant_created_at", table_name="customers")
    op.drop_index("uq_customer_restaurant_email_ci", table_name="customers")
    op.drop_table("customers")

    op.drop_index("ix_forecast_runs_restaurant_branch_created", table_name="forecast_runs")
    op.drop_constraint(
        "fk_forecast_run_branch_restaurant",
        "forecast_runs",
        type_="foreignkey",
    )
    op.drop_column("forecast_runs", "branch_id")

    op.drop_index(
        "uq_waste_observation_restaurant_branch_date_item_ci",
        table_name="waste_daily_observations",
    )
    op.drop_index(
        "uq_waste_observation_restaurant_date_item_global_ci",
        table_name="waste_daily_observations",
    )
    op.drop_constraint(
        "fk_waste_observation_branch_restaurant",
        "waste_daily_observations",
        type_="foreignkey",
    )
    op.drop_column("waste_daily_observations", "branch_id")
    op.create_index(
        "uq_waste_observation_restaurant_date_item_ci",
        "waste_daily_observations",
        ["restaurant_id", "business_date", sa.text("lower(item_name)")],
        unique=True,
    )

    op.drop_index("ix_waste_records_restaurant_date", table_name="waste_records")
    op.drop_constraint(
        "fk_waste_record_ingredient_restaurant",
        "waste_records",
        type_="foreignkey",
    )
    op.drop_constraint(
        "fk_waste_record_branch_restaurant",
        "waste_records",
        type_="foreignkey",
    )
    op.drop_constraint(
        "uq_waste_records_restaurant_id_id",
        "waste_records",
        type_="unique",
    )
    op.drop_column("waste_records", "created_at")
    op.drop_column("waste_records", "ingredient_id")
    op.drop_column("waste_records", "branch_id")

    op.drop_index(
        "ix_sales_lines_restaurant_branch_date",
        table_name="sales_lines",
    )
    op.drop_constraint(
        "fk_sales_line_branch_restaurant",
        "sales_lines",
        type_="foreignkey",
    )
    op.drop_column("sales_lines", "branch_id")

    op.drop_constraint("fk_membership_role", "restaurant_memberships", type_="foreignkey")
    op.drop_column("restaurant_memberships", "updated_at")
    op.drop_column("restaurant_memberships", "created_at")
    op.drop_table("roles")

    op.drop_column("recipes", "updated_at")
    op.drop_column("menu_categories", "updated_at")
    op.drop_column("menu_items", "updated_at")
    op.drop_column("menu_items", "created_at")
    op.drop_column("ingredients", "updated_at")
    op.drop_column("ingredients", "created_at")
    op.drop_column("branches", "updated_at")
    op.drop_column("restaurants", "updated_at")
    op.drop_column("users", "updated_at")
