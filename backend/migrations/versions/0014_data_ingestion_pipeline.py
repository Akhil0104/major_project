"""Add data ingestion tables and daily training dataset tables.

Revision ID: 0014_data_ingestion_pipeline
Revises: 0013_auth_otp_two_factor
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0014_data_ingestion_pipeline"
down_revision: str | None = "0013_auth_otp_two_factor"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "data_sources",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("restaurant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("branch_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("source_name", sa.String(length=160), nullable=False),
        sa.Column("source_type", sa.String(length=40), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("configuration_metadata", sa.JSON(), nullable=False),
        sa.Column("created_by", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column(
            "is_active",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column(
            "is_synthetic",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("length(trim(source_name)) > 0", name="ck_data_source_name_not_blank"),
        sa.CheckConstraint(
            "source_type IN ('excel_upload', 'csv_upload', 'postgres_existing', "
            "'manual_entry', 'external_pos_api', 'public_dataset', 'synthetic_demo')",
            name="ck_data_source_type",
        ),
        sa.ForeignKeyConstraint(["restaurant_id"], ["restaurants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["restaurant_id", "branch_id"],
            ["branches.restaurant_id", "branches.id"],
            ondelete="RESTRICT",
            name="fk_data_source_branch_restaurant",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("restaurant_id", "id", name="uq_data_sources_restaurant_id_id"),
    )
    op.create_index("ix_data_sources_restaurant_id", "data_sources", ["restaurant_id"])
    op.create_index(
        "ix_data_sources_restaurant_branch", "data_sources", ["restaurant_id", "branch_id"]
    )
    op.create_index(
        "uq_data_sources_restaurant_name_ci",
        "data_sources",
        ["restaurant_id", sa.text("lower(source_name)")],
        unique=True,
    )

    op.create_table(
        "dataset_imports",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("restaurant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("branch_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("data_source_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("created_by", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("dataset_type", sa.String(length=40), nullable=False),
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column("file_hash", sa.String(length=64), nullable=False),
        sa.Column("file_size", sa.Integer(), nullable=False),
        sa.Column("file_type", sa.String(length=16), nullable=False),
        sa.Column("selected_sheet", sa.String(length=128), nullable=True),
        sa.Column("column_mapping", sa.JSON(), nullable=False),
        sa.Column("staged_payload", sa.JSON(), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column(
            "is_synthetic",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column("total_rows", sa.Integer(), nullable=False),
        sa.Column("accepted_rows", sa.Integer(), nullable=False),
        sa.Column("rejected_rows", sa.Integer(), nullable=False),
        sa.Column("date_range_start", sa.Date(), nullable=True),
        sa.Column("date_range_end", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "length(trim(filename)) > 0", name="ck_dataset_import_filename_not_blank"
        ),
        sa.CheckConstraint("file_size > 0", name="ck_dataset_import_file_size_positive"),
        sa.CheckConstraint(
            "file_type IN ('csv', 'xlsx', 'postgres', 'manual', 'api', 'synthetic')",
            name="ck_dataset_import_file_type",
        ),
        sa.CheckConstraint(
            "dataset_type IN ('sales', 'orders', 'menu_items', 'inventory', "
            "'ingredients', 'procurement', 'expenses', 'customer_activity')",
            name="ck_dataset_import_dataset_type",
        ),
        sa.CheckConstraint(
            "status IN ('uploaded', 'previewed', 'validated', 'confirmed', "
            "'completed', 'failed', 'cancelled')",
            name="ck_dataset_import_status",
        ),
        sa.CheckConstraint(
            "total_rows >= 0 AND accepted_rows >= 0 AND rejected_rows >= 0",
            name="ck_dataset_import_counts_nonnegative",
        ),
        sa.ForeignKeyConstraint(["restaurant_id"], ["restaurants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["restaurant_id", "branch_id"],
            ["branches.restaurant_id", "branches.id"],
            ondelete="RESTRICT",
            name="fk_dataset_import_branch_restaurant",
        ),
        sa.ForeignKeyConstraint(
            ["restaurant_id", "data_source_id"],
            ["data_sources.restaurant_id", "data_sources.id"],
            ondelete="RESTRICT",
            name="fk_dataset_import_source_restaurant",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("restaurant_id", "id", name="uq_dataset_imports_restaurant_id_id"),
    )
    op.create_index("ix_dataset_imports_restaurant_id", "dataset_imports", ["restaurant_id"])
    op.create_index(
        "ix_dataset_imports_restaurant_status",
        "dataset_imports",
        ["restaurant_id", "status"],
    )
    op.create_index("ix_dataset_imports_source", "dataset_imports", ["data_source_id"])
    op.create_index(
        "uq_dataset_import_confirmed_hash",
        "dataset_imports",
        ["restaurant_id", "dataset_type", "file_hash"],
        unique=True,
        postgresql_where=sa.text("status IN ('confirmed', 'completed')"),
    )

    op.create_table(
        "dataset_import_errors",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("import_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("row_number", sa.Integer(), nullable=False),
        sa.Column("column_name", sa.String(length=128), nullable=True),
        sa.Column("error_code", sa.String(length=64), nullable=False),
        sa.Column("error_message", sa.String(length=500), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("row_number >= 1", name="ck_dataset_import_error_row_positive"),
        sa.ForeignKeyConstraint(["import_id"], ["dataset_imports.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_dataset_import_errors_import_id", "dataset_import_errors", ["import_id"])
    op.create_index(
        "ix_dataset_import_errors_import_row",
        "dataset_import_errors",
        ["import_id", "row_number"],
    )

    op.create_table(
        "training_sales_daily",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("restaurant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("branch_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("data_source_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("import_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("business_date", sa.Date(), nullable=False),
        sa.Column("menu_item_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("item_name", sa.String(length=160), nullable=False),
        sa.Column("category", sa.String(length=120), nullable=True),
        sa.Column("quantity_sold", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("order_count", sa.Integer(), nullable=False),
        sa.Column("gross_revenue", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("discount_amount", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("net_revenue", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("unit_price", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("source_record_hash", sa.String(length=64), nullable=False),
        sa.Column(
            "is_synthetic",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("quantity_sold > 0", name="ck_training_sales_qty_positive"),
        sa.CheckConstraint("order_count >= 0", name="ck_training_sales_order_count_nonnegative"),
        sa.CheckConstraint("gross_revenue >= 0", name="ck_training_sales_gross_nonnegative"),
        sa.CheckConstraint("discount_amount >= 0", name="ck_training_sales_discount_nonnegative"),
        sa.CheckConstraint("net_revenue >= 0", name="ck_training_sales_net_nonnegative"),
        sa.CheckConstraint("unit_price >= 0", name="ck_training_sales_unit_price_nonnegative"),
        sa.CheckConstraint("length(trim(item_name)) > 0", name="ck_training_sales_item_not_blank"),
        sa.ForeignKeyConstraint(["restaurant_id"], ["restaurants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["restaurant_id", "branch_id"],
            ["branches.restaurant_id", "branches.id"],
            ondelete="RESTRICT",
            name="fk_training_sales_branch_restaurant",
        ),
        sa.ForeignKeyConstraint(
            ["restaurant_id", "data_source_id"],
            ["data_sources.restaurant_id", "data_sources.id"],
            ondelete="RESTRICT",
            name="fk_training_sales_source_restaurant",
        ),
        sa.ForeignKeyConstraint(
            ["restaurant_id", "import_id"],
            ["dataset_imports.restaurant_id", "dataset_imports.id"],
            ondelete="CASCADE",
            name="fk_training_sales_import_restaurant",
        ),
        sa.ForeignKeyConstraint(
            ["restaurant_id", "menu_item_id"],
            ["menu_items.restaurant_id", "menu_items.id"],
            ondelete="RESTRICT",
            name="fk_training_sales_menu_item_restaurant",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_training_sales_daily_restaurant_id", "training_sales_daily", ["restaurant_id"]
    )
    op.create_index(
        "ix_training_sales_restaurant_date",
        "training_sales_daily",
        ["restaurant_id", "business_date"],
    )
    op.create_index(
        "ix_training_sales_branch_date", "training_sales_daily", ["branch_id", "business_date"]
    )
    op.create_index("ix_training_sales_import", "training_sales_daily", ["import_id"])
    op.create_index(
        "uq_training_sales_record_hash",
        "training_sales_daily",
        ["restaurant_id", "source_record_hash"],
        unique=True,
    )

    op.create_table(
        "training_inventory_daily",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("restaurant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("branch_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("data_source_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("import_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("business_date", sa.Date(), nullable=False),
        sa.Column("ingredient_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("ingredient_name", sa.String(length=160), nullable=False),
        sa.Column("opening_quantity", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("received_quantity", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("consumed_quantity", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("wasted_quantity", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("closing_quantity", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("unit", sa.String(length=32), nullable=False),
        sa.Column("unit_cost", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("source_record_hash", sa.String(length=64), nullable=False),
        sa.Column(
            "is_synthetic",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("opening_quantity >= 0", name="ck_training_inv_opening_nonnegative"),
        sa.CheckConstraint("received_quantity >= 0", name="ck_training_inv_received_nonnegative"),
        sa.CheckConstraint("consumed_quantity >= 0", name="ck_training_inv_consumed_nonnegative"),
        sa.CheckConstraint("wasted_quantity >= 0", name="ck_training_inv_wasted_nonnegative"),
        sa.CheckConstraint("closing_quantity >= 0", name="ck_training_inv_closing_nonnegative"),
        sa.CheckConstraint("unit_cost >= 0", name="ck_training_inv_unit_cost_nonnegative"),
        sa.CheckConstraint(
            "length(trim(ingredient_name)) > 0", name="ck_training_inv_ingredient_not_blank"
        ),
        sa.CheckConstraint("length(trim(unit)) > 0", name="ck_training_inv_unit_not_blank"),
        sa.ForeignKeyConstraint(["restaurant_id"], ["restaurants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["restaurant_id", "branch_id"],
            ["branches.restaurant_id", "branches.id"],
            ondelete="RESTRICT",
            name="fk_training_inv_branch_restaurant",
        ),
        sa.ForeignKeyConstraint(
            ["restaurant_id", "data_source_id"],
            ["data_sources.restaurant_id", "data_sources.id"],
            ondelete="RESTRICT",
            name="fk_training_inv_source_restaurant",
        ),
        sa.ForeignKeyConstraint(
            ["restaurant_id", "import_id"],
            ["dataset_imports.restaurant_id", "dataset_imports.id"],
            ondelete="CASCADE",
            name="fk_training_inv_import_restaurant",
        ),
        sa.ForeignKeyConstraint(
            ["restaurant_id", "ingredient_id"],
            ["ingredients.restaurant_id", "ingredients.id"],
            ondelete="RESTRICT",
            name="fk_training_inv_ingredient_restaurant",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_training_inventory_daily_restaurant_id",
        "training_inventory_daily",
        ["restaurant_id"],
    )
    op.create_index(
        "ix_training_inv_restaurant_date",
        "training_inventory_daily",
        ["restaurant_id", "business_date"],
    )
    op.create_index(
        "ix_training_inv_branch_date",
        "training_inventory_daily",
        ["branch_id", "business_date"],
    )
    op.create_index("ix_training_inv_import", "training_inventory_daily", ["import_id"])
    op.create_index(
        "uq_training_inv_record_hash",
        "training_inventory_daily",
        ["restaurant_id", "source_record_hash"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_table("training_inventory_daily")
    op.drop_table("training_sales_daily")
    op.drop_table("dataset_import_errors")
    op.drop_table("dataset_imports")
    op.drop_table("data_sources")
