"""Add user email verification, two-factor fields, token_version, and auth_otp_challenges.

Revision ID: 0013_auth_otp_two_factor
Revises: 0012_supplier_catalog_po
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0013_auth_otp_two_factor"
down_revision: str | None = "0012_supplier_catalog_po"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "email_verified",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )
    op.add_column(
        "users",
        sa.Column("email_verified_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "users",
        sa.Column(
            "two_factor_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )
    op.add_column(
        "users",
        sa.Column(
            "token_version",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("1"),
        ),
    )

    op.create_table(
        "auth_otp_challenges",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("email_normalized", sa.String(length=320), nullable=False),
        sa.Column("purpose", sa.String(length=32), nullable=False),
        sa.Column("challenge_token_hash", sa.String(length=128), nullable=True),
        sa.Column("otp_hash", sa.String(length=128), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default=sa.text("5")),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "last_sent_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.CheckConstraint(
            "purpose IN ('email_verification', 'password_reset', 'two_factor_login')",
            name="ck_auth_otp_purpose",
        ),
        sa.CheckConstraint("attempts >= 0", name="ck_auth_otp_attempts_nonnegative"),
        sa.CheckConstraint("max_attempts > 0", name="ck_auth_otp_max_attempts_positive"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_auth_otp_email_purpose_created",
        "auth_otp_challenges",
        ["email_normalized", "purpose", "created_at"],
    )
    op.create_index(
        "ix_auth_otp_challenge_token_hash",
        "auth_otp_challenges",
        ["challenge_token_hash"],
    )


def downgrade() -> None:
    op.drop_index("ix_auth_otp_challenge_token_hash", table_name="auth_otp_challenges")
    op.drop_index("ix_auth_otp_email_purpose_created", table_name="auth_otp_challenges")
    op.drop_table("auth_otp_challenges")
    op.drop_column("users", "token_version")
    op.drop_column("users", "two_factor_enabled")
    op.drop_column("users", "email_verified_at")
    op.drop_column("users", "email_verified")
