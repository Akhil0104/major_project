"""Add optional branch_id scoping to restaurant_memberships.

Revision ID: 0017_membership_branch_scope
Revises: 0016_sales_void_and_user_profile
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0017_membership_branch_scope"
down_revision: str | None = "0016_sales_void_and_user_profile"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "restaurant_memberships",
        sa.Column(
            "branch_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("branches.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.create_index(
        "ix_restaurant_memberships_branch_id",
        "restaurant_memberships",
        ["branch_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_restaurant_memberships_branch_id", table_name="restaurant_memberships")
    op.drop_column("restaurant_memberships", "branch_id")
