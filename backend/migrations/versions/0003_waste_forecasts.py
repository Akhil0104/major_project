"""Add waste records and demand forecast provenance.

Revision ID: 0003_waste_forecast
Revises: 0002_sales
Create Date: 2026-12-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_waste_forecast"
down_revision: str | None = "0002_sales"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "waste_records",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("restaurant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("created_by", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("business_date", sa.Date(), nullable=False),
        sa.Column("item_name", sa.String(length=160), nullable=False),
        sa.Column("quantity", sa.Numeric(precision=18, scale=4), nullable=False),
        sa.Column("unit", sa.String(length=32), nullable=False),
        sa.Column("reason", sa.String(length=64), nullable=False),
        sa.CheckConstraint("quantity > 0", name="ck_waste_quantity_positive"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["restaurant_id"], ["restaurants.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_waste_records_restaurant_id", "waste_records", ["restaurant_id"])
    op.create_index("ix_waste_records_business_date", "waste_records", ["business_date"])

    op.create_table(
        "forecast_runs",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("restaurant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("created_by", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("history_start", sa.Date(), nullable=False),
        sa.Column("history_end", sa.Date(), nullable=False),
        sa.Column("horizon_days", sa.Integer(), nullable=False),
        sa.Column("coverage_days", sa.Integer(), nullable=False),
        sa.Column("model_version", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["restaurant_id"], ["restaurants.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_forecast_runs_restaurant_id", "forecast_runs", ["restaurant_id"])

    op.create_table(
        "forecast_points",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("forecast_run_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("item_name", sa.String(length=160), nullable=False),
        sa.Column("forecast_date", sa.Date(), nullable=False),
        sa.Column("expected_quantity", sa.Numeric(precision=18, scale=4), nullable=False),
        sa.Column("observed_minimum", sa.Numeric(precision=18, scale=4), nullable=False),
        sa.Column("observed_maximum", sa.Numeric(precision=18, scale=4), nullable=False),
        sa.ForeignKeyConstraint(["forecast_run_id"], ["forecast_runs.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_forecast_points_forecast_run_id", "forecast_points", ["forecast_run_id"])


def downgrade() -> None:
    op.drop_index("ix_forecast_points_forecast_run_id", table_name="forecast_points")
    op.drop_table("forecast_points")
    op.drop_index("ix_forecast_runs_restaurant_id", table_name="forecast_runs")
    op.drop_table("forecast_runs")
    op.drop_index("ix_waste_records_business_date", table_name="waste_records")
    op.drop_index("ix_waste_records_restaurant_id", table_name="waste_records")
    op.drop_table("waste_records")
