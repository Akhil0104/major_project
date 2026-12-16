from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

ForecastMethod = Literal["daily_average", "day_of_week"]


class ForecastRequest(BaseModel):
    horizon_days: int = Field(default=7, ge=1, le=14)
    branch_id: UUID | None = None
    method: ForecastMethod = "daily_average"


class ForecastPointResponse(BaseModel):
    item_name: str
    forecast_date: date
    expected_quantity: Decimal
    observed_minimum: Decimal
    observed_maximum: Decimal


class ForecastResponse(BaseModel):
    run_id: UUID
    branch_id: UUID | None = None
    status: str
    model_version: str
    history_start: date
    history_end: date
    coverage_days: int
    minimum_coverage_days: int
    horizon_days: int
    explanation: str
    mae: Decimal | None = None
    rmse: Decimal | None = None
    points: list[ForecastPointResponse]
    created_at: datetime
