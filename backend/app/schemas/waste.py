from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from app.schemas.common import InputSchema, ListResponse, ResponseSchema

WasteCategory = Literal[
    "expired",
    "over_preparation",
    "spoilage",
    "preparation_mistakes",
    "damaged",
    "unsold",
]


class WasteEntry(InputSchema):
    business_date: date
    item_name: str = Field(min_length=1, max_length=160)
    quantity: Decimal = Field(gt=0, max_digits=18, decimal_places=4)
    unit: str = Field(min_length=1, max_length=32)
    reason: str = Field(min_length=1, max_length=64)
    waste_category: WasteCategory = "over_preparation"

    @field_validator("item_name", "unit", "reason")
    @classmethod
    def reject_blank_values(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("This value cannot be blank.")
        return normalized


class WasteResponse(WasteEntry):
    id: UUID
    branch_id: UUID | None = None
    branch_name: str | None = None
    ingredient_id: UUID | None = None
    ingredient_name: str | None = None
    estimated_cost: Decimal | None = None


class WasteRecordCreate(WasteEntry):
    branch_id: UUID | None = None
    ingredient_id: UUID | None = None


class WasteRecordResponse(ResponseSchema):
    id: UUID
    restaurant_id: UUID
    branch_id: UUID | None
    branch_name: str | None = None
    ingredient_id: UUID | None
    ingredient_name: str | None = None
    business_date: date
    item_name: str
    quantity: Decimal
    unit: str
    reason: str
    waste_category: WasteCategory = "over_preparation"
    estimated_cost: Decimal | None = None
    created_at: datetime | None


WasteRecordListResponse = ListResponse[WasteRecordResponse]


class WasteSummaryItem(BaseModel):
    item_name: str
    unit: str
    wasted_quantity: Decimal
    record_count: int


class WasteCategorySummaryItem(BaseModel):
    waste_category: str
    wasted_quantity: Decimal
    waste_cost: Decimal
    record_count: int


class WasteSummaryResponse(BaseModel):
    restaurant_id: UUID
    branch_id: UUID | None = None
    currency: str | None = None
    start_date: date
    end_date: date
    total_waste_cost: Decimal = Decimal("0.0000")
    items: list[WasteSummaryItem]
    by_category: list[WasteCategorySummaryItem] = []
