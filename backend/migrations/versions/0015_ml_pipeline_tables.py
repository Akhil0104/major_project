"""Add ML training runs, model versions, predictions, and business anomalies tables.

Revision ID: 0015_ml_pipeline_tables
Revises: 0014_data_ingestion_pipeline
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0015_ml_pipeline_tables"
down_revision: str | None = "0014_data_ingestion_pipeline"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "ml_training_runs",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("restaurant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("branch_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("dataset_import_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("model_type", sa.String(length=48), nullable=False),
        sa.Column("algorithm", sa.String(length=64), nullable=False),
        sa.Column("target_variable", sa.String(length=64), nullable=False),
        sa.Column("training_start_date", sa.Date(), nullable=True),
        sa.Column("training_end_date", sa.Date(), nullable=True),
        sa.Column("training_rows", sa.Integer(), nullable=False),
        sa.Column("validation_rows", sa.Integer(), nullable=False),
        sa.Column("test_rows", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("metrics_json", sa.JSON(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "model_type IN ('sales_forecast', 'menu_item_demand', 'inventory_consumption', "
            "'revenue_anomaly', 'inventory_anomaly', 'menu_performance')",
            name="ck_ml_run_model_type",
        ),
        sa.CheckConstraint(
            "status IN ('queued', 'running', 'completed', 'failed', 'insufficient_data')",
            name="ck_ml_run_status",
        ),
        sa.CheckConstraint(
            "training_rows >= 0 AND validation_rows >= 0 AND test_rows >= 0",
            name="ck_ml_run_row_counts_nonnegative",
        ),
        sa.ForeignKeyConstraint(["restaurant_id"], ["restaurants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["restaurant_id", "branch_id"],
            ["branches.restaurant_id", "branches.id"],
            ondelete="RESTRICT",
            name="fk_ml_run_branch_restaurant",
        ),
        sa.ForeignKeyConstraint(
            ["restaurant_id", "dataset_import_id"],
            ["dataset_imports.restaurant_id", "dataset_imports.id"],
            ondelete="RESTRICT",
            name="fk_ml_run_import_restaurant",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("restaurant_id", "id", name="uq_ml_training_runs_restaurant_id_id"),
    )
    op.create_index("ix_ml_training_runs_restaurant_id", "ml_training_runs", ["restaurant_id"])
    op.create_index(
        "ix_ml_training_runs_restaurant_status",
        "ml_training_runs",
        ["restaurant_id", "status"],
    )

    op.create_table(
        "ml_model_versions",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("restaurant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("model_name", sa.String(length=160), nullable=False),
        sa.Column("model_type", sa.String(length=48), nullable=False),
        sa.Column("algorithm", sa.String(length=64), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("target_variable", sa.String(length=64), nullable=False),
        sa.Column("feature_columns_json", sa.JSON(), nullable=False),
        sa.Column("hyperparameters_json", sa.JSON(), nullable=False),
        sa.Column("evaluation_metrics_json", sa.JSON(), nullable=False),
        sa.Column("artifact_uri", sa.String(length=500), nullable=False),
        sa.Column("artifact_blob", sa.LargeBinary(), nullable=True),
        sa.Column("training_run_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("model_status", sa.String(length=24), nullable=False),
        sa.Column("trained_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("version >= 1", name="ck_ml_model_version_positive"),
        sa.CheckConstraint(
            "model_status IN ('candidate', 'active', 'archived', 'failed')",
            name="ck_ml_model_status",
        ),
        sa.ForeignKeyConstraint(["restaurant_id"], ["restaurants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["restaurant_id", "training_run_id"],
            ["ml_training_runs.restaurant_id", "ml_training_runs.id"],
            ondelete="RESTRICT",
            name="fk_ml_model_training_run_restaurant",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("restaurant_id", "id", name="uq_ml_model_versions_restaurant_id_id"),
        sa.UniqueConstraint(
            "restaurant_id", "model_type", "version", name="uq_ml_model_versions_type_ver"
        ),
    )
    op.create_index("ix_ml_model_versions_restaurant_id", "ml_model_versions", ["restaurant_id"])
    op.create_index(
        "ix_ml_model_versions_restaurant_type",
        "ml_model_versions",
        ["restaurant_id", "model_type", "model_status"],
    )

    op.create_table(
        "ml_predictions",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("restaurant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("branch_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("model_version_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("entity_type", sa.String(length=48), nullable=False),
        sa.Column("entity_id", sa.String(length=160), nullable=False),
        sa.Column("target_date", sa.Date(), nullable=False),
        sa.Column("prediction_horizon", sa.Integer(), nullable=False),
        sa.Column("predicted_value", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("lower_bound", sa.Numeric(precision=14, scale=4), nullable=True),
        sa.Column("upper_bound", sa.Numeric(precision=14, scale=4), nullable=True),
        sa.Column("actual_value", sa.Numeric(precision=14, scale=4), nullable=True),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("prediction_horizon >= 1", name="ck_ml_prediction_horizon_positive"),
        sa.ForeignKeyConstraint(["restaurant_id"], ["restaurants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["restaurant_id", "branch_id"],
            ["branches.restaurant_id", "branches.id"],
            ondelete="RESTRICT",
            name="fk_ml_prediction_branch_restaurant",
        ),
        sa.ForeignKeyConstraint(
            ["restaurant_id", "model_version_id"],
            ["ml_model_versions.restaurant_id", "ml_model_versions.id"],
            ondelete="CASCADE",
            name="fk_ml_prediction_model_restaurant",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ml_predictions_restaurant_id", "ml_predictions", ["restaurant_id"])
    op.create_index(
        "ix_ml_predictions_restaurant_date", "ml_predictions", ["restaurant_id", "target_date"]
    )
    op.create_index(
        "ix_ml_predictions_model_date", "ml_predictions", ["model_version_id", "target_date"]
    )

    op.create_table(
        "business_anomalies",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("restaurant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("branch_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("anomaly_type", sa.String(length=48), nullable=False),
        sa.Column("metric_name", sa.String(length=80), nullable=False),
        sa.Column("observed_value", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("expected_value", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("anomaly_score", sa.Numeric(precision=10, scale=4), nullable=False),
        sa.Column("severity", sa.String(length=16), nullable=False),
        sa.Column("detected_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.CheckConstraint(
            "anomaly_type IN ('revenue_anomaly', 'inventory_anomaly')",
            name="ck_business_anomaly_type",
        ),
        sa.CheckConstraint(
            "severity IN ('low', 'medium', 'high', 'critical')",
            name="ck_business_anomaly_severity",
        ),
        sa.CheckConstraint(
            "status IN ('open', 'acknowledged', 'resolved', 'dismissed')",
            name="ck_business_anomaly_status",
        ),
        sa.ForeignKeyConstraint(["restaurant_id"], ["restaurants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["restaurant_id", "branch_id"],
            ["branches.restaurant_id", "branches.id"],
            ondelete="RESTRICT",
            name="fk_business_anomaly_branch_restaurant",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_business_anomalies_restaurant_id", "business_anomalies", ["restaurant_id"])
    op.create_index(
        "ix_business_anomalies_restaurant_detected",
        "business_anomalies",
        ["restaurant_id", "detected_at"],
    )


def downgrade() -> None:
    op.drop_table("business_anomalies")
    op.drop_table("ml_predictions")
    op.drop_table("ml_model_versions")
    op.drop_table("ml_training_runs")
