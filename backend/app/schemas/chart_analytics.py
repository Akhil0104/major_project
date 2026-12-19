from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

ChartType = Literal["line", "bar", "donut"]


class ChartDataset(BaseModel):
    label: str
    data: list[float]


class StructuredChart(BaseModel):
    id: str
    chart_type: ChartType
    title: str
    subtitle: str | None = None
    labels: list[str]
    datasets: list[ChartDataset]
    unit: str | None = None


class AnalyticsChartsResponse(BaseModel):
    restaurant_id: UUID
    branch_id: UUID | None
    start_date: date
    end_date: date
    granularity: Literal["daily", "weekly", "monthly", "yearly"]
    currency: str
    charts: list[StructuredChart]


class AiReportRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    start_date: date
    end_date: date
    branch_id: UUID | None = None
    granularity: Literal["daily", "weekly", "monthly", "yearly"] = "daily"


class AiReportMetric(BaseModel):
    label: str
    value: str


class AiReportResponse(BaseModel):
    restaurant_id: UUID
    branch_id: UUID | None
    start_date: date
    end_date: date
    currency: str
    question: str
    executive_summary: str
    key_metrics: list[AiReportMetric]
    charts: list[StructuredChart]
    identified_trends: list[str]
    observations: list[str]
    recommended_actions: list[str]
    uncertainty_notes: list[str]
    llm_used: bool
    model_name: str | None = None
