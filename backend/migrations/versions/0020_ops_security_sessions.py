"""Add auth refresh tokens, 2FA recovery codes, waste categories, and PO finance fields.

Revision ID: 0020_ops_security_sessions
Revises: 0019_payments_marketing
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0020_ops_security_sessions"
down_revision: str | None = "0019_payments_marketing"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "auth_refresh_tokens",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("token_hash", sa.String(length=128), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("replaced_by_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("user_agent", sa.String(length=255), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.UniqueConstraint("token_hash", name="uq_auth_refresh_tokens_token_hash"),
    )
    op.create_index(
        "ix_auth_refresh_tokens_user_id",
        "auth_refresh_tokens",
        ["user_id"],
    )
    op.create_index(
        "ix_auth_refresh_tokens_user_expires",
        "auth_refresh_tokens",
        ["user_id", "expires_at"],
    )

    op.create_table(
        "two_factor_recovery_codes",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("code_hash", sa.String(length=128), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
    )
    op.create_index(
        "ix_two_factor_recovery_codes_user_id",
        "two_factor_recovery_codes",
        ["user_id"],
    )
    op.create_index(
        "ix_two_factor_recovery_codes_user_used",
        "two_factor_recovery_codes",
        ["user_id", "used_at"],
    )

    with op.batch_alter_table("waste_records") as batch_op:
        batch_op.add_column(
            sa.Column(
                "waste_category",
                sa.String(length=40),
                nullable=False,
                server_default=sa.text("'over_preparation'"),
            )
        )
        batch_op.create_check_constraint(
            "ck_waste_record_category",
            "waste_category IN ('expired', 'over_preparation', 'spoilage', "
            "'preparation_mistakes', 'damaged', 'unsold')",
        )

    with op.batch_alter_table("purchase_orders") as batch_op:
        batch_op.drop_constraint("ck_purchase_order_status", type_="check")
        batch_op.create_check_constraint(
            "ck_purchase_order_status",
            "status IN ('draft', 'pending_approval', 'approved', 'rejected', "
            "'submitted', 'ordered', 'partially_received', 'received', 'cancelled')",
        )
        batch_op.add_column(
            sa.Column(
                "tax_amount",
                sa.Numeric(18, 4),
                nullable=False,
                server_default=sa.text("0"),
            )
        )
        batch_op.add_column(
            sa.Column(
                "payment_status",
                sa.String(length=24),
                nullable=False,
                server_default=sa.text("'unpaid'"),
            )
        )
        batch_op.create_check_constraint(
            "ck_purchase_order_tax_nonnegative",
            "tax_amount >= 0",
        )
        batch_op.create_check_constraint(
            "ck_purchase_order_payment_status",
            "payment_status IN ('unpaid', 'partial', 'paid')",
        )

    op.add_column(
        "expenses",
        sa.Column(
            "purchase_order_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("purchase_orders.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.create_index(
        "ix_expenses_purchase_order_id",
        "expenses",
        ["purchase_order_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_expenses_purchase_order_id", table_name="expenses")
    op.drop_column("expenses", "purchase_order_id")

    with op.batch_alter_table("purchase_orders") as batch_op:
        batch_op.drop_constraint("ck_purchase_order_payment_status", type_="check")
        batch_op.drop_constraint("ck_purchase_order_tax_nonnegative", type_="check")
        batch_op.drop_column("payment_status")
        batch_op.drop_column("tax_amount")
        batch_op.drop_constraint("ck_purchase_order_status", type_="check")
        batch_op.create_check_constraint(
            "ck_purchase_order_status",
            "status IN ('draft', 'approved', 'rejected', 'submitted', "
            "'partially_received', 'received', 'cancelled')",
        )

    with op.batch_alter_table("waste_records") as batch_op:
        batch_op.drop_constraint("ck_waste_record_category", type_="check")
        batch_op.drop_column("waste_category")

    op.drop_index("ix_two_factor_recovery_codes_user_used", table_name="two_factor_recovery_codes")
    op.drop_index("ix_two_factor_recovery_codes_user_id", table_name="two_factor_recovery_codes")
    op.drop_table("two_factor_recovery_codes")

    op.drop_index("ix_auth_refresh_tokens_user_expires", table_name="auth_refresh_tokens")
    op.drop_index("ix_auth_refresh_tokens_user_id", table_name="auth_refresh_tokens")
    op.drop_table("auth_refresh_tokens")
