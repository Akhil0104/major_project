"""Add daily preparation and waste observations.

Revision ID: 0005_waste_obs
Revises: 0004_menu
Create Date: 2026-12-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005_waste_obs"
down_revision: str | None = "0004_menu"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "waste_daily_observations",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("restaurant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("created_by", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("business_date", sa.Date(), nullable=False),
        sa.Column("item_name", sa.String(length=160), nullable=False),
        sa.Column("prepared_quantity", sa.Numeric(precision=18, scale=4), nullable=False),
        sa.Column("discarded_quantity", sa.Numeric(precision=18, scale=4), nullable=False),
        sa.CheckConstraint(
            "prepared_quantity >= 0",
            name="ck_waste_observation_prepared_nonnegative",
        ),
        sa.CheckConstraint(
            "discarded_quantity >= 0",
            name="ck_waste_observation_discarded_nonnegative",
        ),
        sa.CheckConstraint(
            "discarded_quantity <= prepared_quantity",
            name="ck_waste_observation_discarded_not_over_prepared",
        ),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["restaurant_id"], ["restaurants.id"], ondelete="CASCADE"),
        sa.UniqueConstraint(
            "restaurant_id",
            "business_date",
            "item_name",
            name="uq_waste_observation_restaurant_date_item",
        ),
    )
    op.create_index(
        "ix_waste_daily_observations_restaurant_id",
        "waste_daily_observations",
        ["restaurant_id"],
    )
    op.create_index(
        "ix_waste_daily_observations_business_date",
        "waste_daily_observations",
        ["business_date"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_waste_daily_observations_business_date",
        table_name="waste_daily_observations",
    )
    op.drop_index(
        "ix_waste_daily_observations_restaurant_id",
        table_name="waste_daily_observations",
    )
    op.drop_table("waste_daily_observations")
