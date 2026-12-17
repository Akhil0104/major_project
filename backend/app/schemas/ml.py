from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

MlModelType = Literal[
    "sales_forecast",
    "menu_item_demand",
    "inventory_consumption",
    "revenue_anomaly",
    "inventory_anomaly",
    "menu_performance",
]

MlAlgorithm = Literal[
    "hist_gradient_boosting",
    "random_forest",
    "ridge",
    "isolation_forest",
    "robust_zscore",
    "menu_engineering",
]

MlRunStatus = Literal["queued", "running", "completed", "failed", "insufficient_data"]
MlModelStatus = Literal["candidate", "active", "archived", "failed"]


class MlTrainingRunCreate(BaseModel):
    model_type: MlModelType
    algorithm: MlAlgorithm = "hist_gradient_boosting"
    branch_id: UUID | None = None
    dataset_import_id: UUID | None = None
    training_start_date: date | None = None
    training_end_date: date | None = None
    include_synthetic: bool = False
    auto_activate: bool = False


class MlTrainingRunResponse(BaseModel):
    id: UUID
    restaurant_id: UUID
    branch_id: UUID | None
    dataset_import_id: UUID | None
    model_type: MlModelType
    algorithm: str
    target_variable: str
    training_start_date: date | None
    training_end_date: date | None
    training_rows: int
    validation_rows: int
    test_rows: int
    status: MlRunStatus
    started_at: datetime | None
    completed_at: datetime | None
    metrics_json: dict[str, Any] | None
    error_message: str | None
    created_at: datetime


class MlModelVersionResponse(BaseModel):
    id: UUID
    restaurant_id: UUID
    model_name: str
    model_type: MlModelType
    algorithm: str
    version: int
    target_variable: str
    feature_columns_json: list[str]
    hyperparameters_json: dict[str, Any]
    evaluation_metrics_json: dict[str, Any]
    artifact_uri: str
    training_run_id: UUID
    model_status: MlModelStatus
    trained_at: datetime
    created_at: datetime


class MlForecastGenerateRequest(BaseModel):
    model_type: Literal["sales_forecast", "menu_item_demand", "inventory_consumption"]
    horizon_days: int = Field(default=7, ge=1, le=30)
    branch_id: UUID | None = None


class MlPredictionResponse(BaseModel):
    id: UUID
    restaurant_id: UUID
    branch_id: UUID | None
    model_version_id: UUID
    entity_type: str
    entity_id: str
    target_date: date
    prediction_horizon: int
    predicted_value: Decimal
    lower_bound: Decimal | None
    upper_bound: Decimal | None
    actual_value: Decimal | None
    generated_at: datetime


class MlPredictionComparisonResponse(BaseModel):
    prediction_id: UUID
    target_date: date
    entity_type: str
    entity_id: str
    predicted_value: Decimal
    actual_value: Decimal | None
    absolute_error: Decimal | None
    percentage_error: Decimal | None


class BusinessAnomalyResponse(BaseModel):
    id: UUID
    restaurant_id: UUID
    branch_id: UUID | None
    anomaly_type: Literal["revenue_anomaly", "inventory_anomaly"]
    metric_name: str
    observed_value: Decimal
    expected_value: Decimal
    anomaly_score: Decimal
    severity: Literal["low", "medium", "high", "critical"]
    detected_at: datetime
    status: Literal["open", "acknowledged", "resolved", "dismissed"]
    explanation: str


class BusinessAnomalyStatusUpdate(BaseModel):
    status: Literal["open", "acknowledged", "resolved", "dismissed"]


class MenuPerformanceItem(BaseModel):
    item_name: str
    category: str | None
    sales_quantity: Decimal
    revenue: Decimal
    estimated_cost: Decimal
    contribution_margin: Decimal
    popularity_share: Decimal


class MenuPerformanceAnalysisResponse(BaseModel):
    restaurant_id: UUID
    branch_id: UUID | None
    total_revenue: Decimal
    total_quantity: Decimal
    items: list[MenuPerformanceItem]
