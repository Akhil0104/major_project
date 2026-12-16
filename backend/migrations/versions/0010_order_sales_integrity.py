"""Harden order lifecycle and sales integrity constraints.

Revision ID: 0010_order_sales_integrity
Revises: 0009_restaurant_operations
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010_order_sales_integrity"
down_revision: str | None = "0009_restaurant_operations"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("import_batches", sa.Column("branch_id", sa.Uuid(as_uuid=True), nullable=True))
    op.add_column("import_batches", sa.Column("file_sha256", sa.String(length=64), nullable=True))
    op.create_foreign_key(
        "fk_import_batch_branch_restaurant",
        "import_batches",
        "branches",
        ["restaurant_id", "branch_id"],
        ["restaurant_id", "id"],
        ondelete="RESTRICT",
    )
    op.create_index(
        "uq_import_batch_branch_sha256",
        "import_batches",
        ["restaurant_id", "branch_id", "file_sha256"],
        unique=True,
        postgresql_where=sa.text("file_sha256 IS NOT NULL AND branch_id IS NOT NULL"),
    )
    op.create_index(
        "uq_import_batch_restaurant_sha256",
        "import_batches",
        ["restaurant_id", "file_sha256"],
        unique=True,
        postgresql_where=sa.text("file_sha256 IS NOT NULL AND branch_id IS NULL"),
    )

    op.add_column("sales_lines", sa.Column("order_item_id", sa.Uuid(as_uuid=True), nullable=True))
    op.add_column(
        "sales_lines",
        sa.Column(
            "source",
            sa.String(length=16),
            server_default=sa.text("'manual'"),
            nullable=False,
        ),
    )
    op.add_column(
        "sales_lines",
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
    )
    op.create_check_constraint(
        "ck_sales_source",
        "sales_lines",
        "source IN ('manual', 'import', 'order')",
    )
    op.create_foreign_key(
        "fk_sales_line_order_item_restaurant",
        "sales_lines",
        "order_items",
        ["restaurant_id", "order_item_id"],
        ["restaurant_id", "id"],
        ondelete="RESTRICT",
    )
    op.create_index(
        "uq_sales_line_order_item_unique",
        "sales_lines",
        ["restaurant_id", "order_item_id"],
        unique=True,
        postgresql_where=sa.text("order_item_id IS NOT NULL"),
    )

    op.add_column(
        "orders",
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "orders",
        sa.Column("cancellation_reason", sa.String(length=255), nullable=True),
    )
    op.create_check_constraint(
        "ck_order_cancellation_timestamp",
        "orders",
        "(status = 'cancelled' AND cancelled_at IS NOT NULL) "
        "OR (status <> 'cancelled' AND cancelled_at IS NULL)",
    )
    op.create_index(
        "uq_orders_branch_order_number_ci",
        "orders",
        ["restaurant_id", "branch_id", sa.text("lower(order_number)")],
        unique=True,
        postgresql_where=sa.text("order_number IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index("uq_orders_branch_order_number_ci", table_name="orders")
    op.drop_constraint("ck_order_cancellation_timestamp", "orders", type_="check")
    op.drop_column("orders", "cancellation_reason")
    op.drop_column("orders", "cancelled_at")

    op.drop_index("uq_sales_line_order_item_unique", table_name="sales_lines")
    op.drop_constraint(
        "fk_sales_line_order_item_restaurant", "sales_lines", type_="foreignkey"
    )
    op.drop_constraint("ck_sales_source", "sales_lines", type_="check")
    op.drop_column("sales_lines", "created_at")
    op.drop_column("sales_lines", "source")
    op.drop_column("sales_lines", "order_item_id")

    op.drop_index("uq_import_batch_restaurant_sha256", table_name="import_batches")
    op.drop_index("uq_import_batch_branch_sha256", table_name="import_batches")
    op.drop_constraint(
        "fk_import_batch_branch_restaurant", "import_batches", type_="foreignkey"
    )
    op.drop_column("import_batches", "file_sha256")
    op.drop_column("import_batches", "branch_id")
