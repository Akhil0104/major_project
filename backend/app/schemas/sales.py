from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from app.schemas.common import InputSchema, ListResponse, UpdateSchema


class SaleEntry(InputSchema):
    business_date: date
    branch_id: UUID | None = None
    item_name: str = Field(min_length=1, max_length=160)
    quantity: Decimal = Field(gt=0, max_digits=18, decimal_places=4)
    unit_price: Decimal = Field(ge=0, max_digits=18, decimal_places=4)

    @field_validator("item_name")
    @classmethod
    def reject_blank_item_name(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("item_name cannot be blank.")
        return normalized


class SaleUpdate(UpdateSchema):
    business_date: date | None = None
    branch_id: UUID | None = None
    item_name: str | None = Field(default=None, min_length=1, max_length=160)
    quantity: Decimal | None = Field(default=None, gt=0, max_digits=18, decimal_places=4)
    unit_price: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=4)

    @field_validator("item_name")
    @classmethod
    def reject_blank_item_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            raise ValueError("item_name cannot be blank.")
        return normalized


class SaleVoidRequest(InputSchema):
    reason: str | None = Field(default=None, max_length=255)


class SaleResponse(BaseModel):
    id: UUID
    business_date: date
    branch_id: UUID | None = None
    branch_name: str | None = None
    item_name: str
    quantity: Decimal
    unit_price: Decimal
    total_amount: Decimal
    source: Literal["manual", "import", "order"] = "manual"
    order_item_id: UUID | None = None
    import_batch_id: UUID | None = None
    voided_at: datetime | None = None
    void_reason: str | None = None
    created_at: datetime | None = None


SaleListResponse = ListResponse[SaleResponse]


class ImportIssue(BaseModel):
    row: int
    message: str


class ImportPreviewResponse(BaseModel):
    valid: bool
    row_count: int
    issues: list[ImportIssue]


class ImportResponse(BaseModel):
    import_id: UUID
    row_count: int


class ImportBatchResponse(BaseModel):
    id: UUID
    restaurant_id: UUID
    branch_id: UUID | None = None
    branch_name: str | None = None
    filename: str
    row_count: int
    file_sha256: str | None = None
    created_at: datetime


ImportBatchListResponse = ListResponse[ImportBatchResponse]


class SalesSummaryResponse(BaseModel):
    restaurant_id: UUID
    branch_id: UUID | None = None
    start_date: date
    end_date: date
    currency: str
    revenue: Decimal
    units_sold: Decimal
    sales_line_count: int
    latest_business_date: date | None


AnalyticsGranularity = Literal["daily", "weekly", "monthly", "yearly"]
SalesReportType = Literal[
    "daily_summary",
    "branch_comparison",
    "item_performance",
    "category_performance",
    "sales_lines",
]


class SalesTimeSeriesPoint(BaseModel):
    period_start: date
    period_end: date
    label: str
    revenue: Decimal
    units_sold: Decimal
    sales_line_count: int
    completed_orders: int


class SalesSourceMetric(BaseModel):
    source: Literal["manual", "import", "order"]
    revenue: Decimal
    units_sold: Decimal
    sales_line_count: int
    revenue_share_pct: Decimal


class BranchPerformanceMetric(BaseModel):
    branch_id: UUID | None = None
    branch_name: str
    is_active: bool | None = None
    revenue: Decimal
    units_sold: Decimal
    sales_line_count: int
    completed_orders: int
    completed_revenue: Decimal
    net_revenue: Decimal
    average_order_value: Decimal | None = None
    revenue_share_pct: Decimal


class ItemSalesPerformanceMetric(BaseModel):
    item_name: str
    menu_item_id: UUID | None = None
    category_name: str | None = None
    units_sold: Decimal
    revenue: Decimal
    sales_line_count: int
    revenue_share_pct: Decimal


class CategoryPerformanceMetric(BaseModel):
    category_id: UUID | None = None
    category_name: str
    units_sold: Decimal
    revenue: Decimal
    sales_line_count: int
    revenue_share_pct: Decimal


class PeriodComparisonSummary(BaseModel):
    previous_start_date: date
    previous_end_date: date
    previous_revenue: Decimal
    previous_units_sold: Decimal
    previous_sales_line_count: int
    previous_completed_orders: int
    revenue_change_pct: Decimal | None = None
    units_change_pct: Decimal | None = None
    orders_change_pct: Decimal | None = None


class SalesAnalyticsResponse(BaseModel):
    restaurant_id: UUID
    branch_id: UUID | None = None
    start_date: date
    end_date: date
    granularity: AnalyticsGranularity
    currency: str
    total_revenue: Decimal
    total_units_sold: Decimal
    total_sales_line_count: int
    completed_orders: int
    completed_revenue: Decimal
    average_order_value: Decimal | None = None
    comparison: PeriodComparisonSummary
    time_series: list[SalesTimeSeriesPoint]
    source_breakdown: list[SalesSourceMetric]
    branch_comparison: list[BranchPerformanceMetric]
    top_items: list[ItemSalesPerformanceMetric]
    low_items: list[ItemSalesPerformanceMetric]
    category_breakdown: list[CategoryPerformanceMetric]

