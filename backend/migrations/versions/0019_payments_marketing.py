"""Add customer_category, payment_transactions, and marketing_campaigns tables.

Revision ID: 0019_payments_marketing
Revises: 0018_inventory_alerts
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0019_payments_marketing"
down_revision: str | None = "0018_inventory_alerts"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "customers",
        sa.Column(
            "customer_category",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'regular'"),
        ),
    )

    op.create_table(
        "payment_transactions",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "restaurant_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("restaurants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("branch_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("order_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("payment_method", sa.String(length=24), nullable=False),
        sa.Column("amount", sa.Numeric(18, 4), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column(
            "payment_status",
            sa.String(length=24),
            nullable=False,
            server_default=sa.text("'paid'"),
        ),
        sa.Column("transaction_date", sa.Date(), nullable=False),
        sa.Column("reference_code", sa.String(length=120), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.CheckConstraint(
            "payment_method IN ('upi', 'card', 'cash', 'netbanking', 'wallet')",
            name="ck_payment_tx_method",
        ),
        sa.CheckConstraint(
            "payment_status IN ('paid', 'failed', 'pending', 'refunded')",
            name="ck_payment_tx_status",
        ),
        sa.CheckConstraint("amount >= 0", name="ck_payment_tx_amount_nonnegative"),
        sa.CheckConstraint("length(currency) = 3", name="ck_payment_tx_currency_length"),
        sa.ForeignKeyConstraint(
            ["restaurant_id", "branch_id"],
            ["branches.restaurant_id", "branches.id"],
            ondelete="RESTRICT",
            name="fk_payment_tx_branch_restaurant",
        ),
        sa.ForeignKeyConstraint(
            ["restaurant_id", "order_id"],
            ["orders.restaurant_id", "orders.id"],
            ondelete="SET NULL",
            name="fk_payment_tx_order_restaurant",
        ),
    )
    op.create_index("ix_payment_tx_restaurant_id", "payment_transactions", ["restaurant_id"])
    op.create_index(
        "ix_payment_tx_restaurant_date",
        "payment_transactions",
        ["restaurant_id", "transaction_date"],
    )
    op.create_index(
        "ix_payment_tx_restaurant_status",
        "payment_transactions",
        ["restaurant_id", "payment_status"],
    )
    op.create_index(
        "uq_payment_tx_restaurant_ref",
        "payment_transactions",
        ["restaurant_id", "reference_code"],
        unique=True,
        postgresql_where=sa.text("reference_code IS NOT NULL"),
        sqlite_where=sa.text("reference_code IS NOT NULL"),
    )

    op.create_table(
        "marketing_campaigns",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "restaurant_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("restaurants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("branch_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("campaign_name", sa.String(length=160), nullable=False),
        sa.Column(
            "channel",
            sa.String(length=48),
            nullable=False,
            server_default=sa.text("'digital'"),
        ),
        sa.Column("spend", sa.Numeric(18, 4), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("clicks", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("conversions", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("campaign_date", sa.Date(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.CheckConstraint("length(trim(campaign_name)) > 0", name="ck_marketing_name_not_blank"),
        sa.CheckConstraint("spend >= 0", name="ck_marketing_spend_nonnegative"),
        sa.CheckConstraint(
            "clicks >= 0 AND conversions >= 0", name="ck_marketing_counts_nonnegative"
        ),
        sa.CheckConstraint("length(currency) = 3", name="ck_marketing_currency_length"),
        sa.ForeignKeyConstraint(
            ["restaurant_id", "branch_id"],
            ["branches.restaurant_id", "branches.id"],
            ondelete="RESTRICT",
            name="fk_marketing_branch_restaurant",
        ),
        sa.UniqueConstraint(
            "restaurant_id",
            "campaign_name",
            "campaign_date",
            name="uq_marketing_campaign_rest_name_date",
        ),
    )
    op.create_index(
        "ix_marketing_campaigns_restaurant_id", "marketing_campaigns", ["restaurant_id"]
    )
    op.create_index(
        "ix_marketing_campaigns_restaurant_date",
        "marketing_campaigns",
        ["restaurant_id", "campaign_date"],
    )


def downgrade() -> None:
    op.drop_index("ix_marketing_campaigns_restaurant_date", table_name="marketing_campaigns")
    op.drop_index("ix_marketing_campaigns_restaurant_id", table_name="marketing_campaigns")
    op.drop_table("marketing_campaigns")

    op.drop_index("uq_payment_tx_restaurant_ref", table_name="payment_transactions")
    op.drop_index("ix_payment_tx_restaurant_status", table_name="payment_transactions")
    op.drop_index("ix_payment_tx_restaurant_date", table_name="payment_transactions")
    op.drop_index("ix_payment_tx_restaurant_id", table_name="payment_transactions")
    op.drop_table("payment_transactions")

    op.drop_column("customers", "customer_category")
