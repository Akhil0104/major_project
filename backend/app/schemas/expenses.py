from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from app.schemas.common import InputSchema, ListResponse, ResponseSchema, UpdateSchema


class ExpenseCreate(InputSchema):
    branch_id: UUID | None = None
    category: str = Field(min_length=1, max_length=80)
    amount: Decimal = Field(gt=0, max_digits=18, decimal_places=4)
    expense_date: date
    description: str | None = Field(default=None, max_length=500)
    receipt_reference: str | None = Field(default=None, max_length=255)

    @field_validator("category", "description", "receipt_reference")
    @classmethod
    def strip_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return value
        normalized = value.strip()
        if not normalized:
            raise ValueError("Text values cannot be blank.")
        return normalized


class ExpenseUpdate(UpdateSchema):
    description: str | None = Field(default=None, max_length=500)
    receipt_reference: str | None = Field(default=None, max_length=255)

    @field_validator("description", "receipt_reference")
    @classmethod
    def strip_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return value
        normalized = value.strip()
        if not normalized:
            raise ValueError("Text values cannot be blank.")
        return normalized


class ExpenseResponse(ResponseSchema):
    id: UUID
    restaurant_id: UUID
    branch_id: UUID | None
    category: str
    amount: Decimal
    currency: str
    expense_date: date
    description: str | None
    receipt_reference: str | None
    voided_at: datetime | None
    created_at: datetime
    branch_name: str | None = None


ExpenseListResponse = ListResponse[ExpenseResponse]


class ExpenseCategoryMetric(BaseModel):
    category: str
    total_amount: Decimal
    record_count: int
    share_pct: Decimal


class ExpenseBranchMetric(BaseModel):
    branch_id: UUID | None
    branch_name: str
    total_amount: Decimal
    record_count: int
    share_pct: Decimal


class ExpenseMonthlyMetric(BaseModel):
    month: str
    total_amount: Decimal
    record_count: int


class ExpenseSummaryResponse(BaseModel):
    restaurant_id: UUID
    branch_id: UUID | None
    start_date: date
    end_date: date
    currency: str
    total_expenses: Decimal
    expense_count: int
    voided_count: int
    sales_revenue: Decimal
    waste_cost: Decimal
    net_operating_result: Decimal
    by_category: list[ExpenseCategoryMetric]
    by_branch: list[ExpenseBranchMetric]
    by_month: list[ExpenseMonthlyMetric]
