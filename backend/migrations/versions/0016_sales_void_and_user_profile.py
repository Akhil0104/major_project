"""Add user profile fields (full_name, phone) and sales_lines void fields.

Revision ID: 0016_sales_void_and_user_profile
Revises: 0015_ml_pipeline_tables
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0016_sales_void_and_user_profile"
down_revision: str | None = "0015_ml_pipeline_tables"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("full_name", sa.String(length=160), nullable=True))
    op.add_column("users", sa.Column("phone", sa.String(length=32), nullable=True))
    op.add_column(
        "sales_lines",
        sa.Column("voided_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "sales_lines",
        sa.Column("void_reason", sa.String(length=255), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("sales_lines", "void_reason")
    op.drop_column("sales_lines", "voided_at")
    op.drop_column("users", "phone")
    op.drop_column("users", "full_name")
