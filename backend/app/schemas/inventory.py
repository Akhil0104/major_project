from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import Field, field_validator

from app.schemas.common import InputSchema, ListResponse, ResponseSchema


class InventoryTransactionCreate(InputSchema):
    branch_id: UUID
    ingredient_id: UUID
    movement_type: Literal["adjustment"] = "adjustment"
    quantity_delta: Decimal = Field(
        allow_inf_nan=False, max_digits=18, decimal_places=4
    )
    note: str | None = Field(default=None, max_length=500)

    @field_validator("quantity_delta")
    @classmethod
    def reject_zero_quantity(cls, value: Decimal) -> Decimal:
        if value == 0:
            raise ValueError("quantity_delta must be nonzero.")
        return value

    @field_validator("note")
    @classmethod
    def strip_note(cls, value: str | None) -> str | None:
        if value is None:
            return value
        normalized = value.strip()
        if not normalized:
            raise ValueError("note cannot be blank.")
        return normalized


class InventoryTransactionResponse(ResponseSchema):
    id: UUID
    restaurant_id: UUID
    branch_id: UUID
    ingredient_id: UUID
    purchase_order_item_id: UUID | None
    order_item_id: UUID | None
    waste_record_id: UUID | None
    transfer_group_id: UUID | None
    movement_type: Literal[
        "purchase_receipt",
        "sale_deduction",
        "waste",
        "adjustment",
        "transfer_in",
        "transfer_out",
        "return",
    ]
    quantity_delta: Decimal
    occurred_at: datetime
    note: str | None
    created_at: datetime
    branch_name: str | None = None
    ingredient_name: str | None = None
    unit: str | None = None


InventoryTransactionListResponse = ListResponse[InventoryTransactionResponse]


class BranchStockItemResponse(ResponseSchema):
    branch_id: UUID
    branch_name: str
    ingredient_id: UUID
    ingredient_name: str
    unit: str
    unit_cost: Decimal
    current_stock: Decimal
    stock_value: Decimal
    low_stock_threshold: Decimal | None
    reorder_level: Decimal | None
    is_low_stock: bool
    needs_reorder: bool
    updated_at: datetime | None


class BranchStockSummaryResponse(ResponseSchema):
    restaurant_id: UUID
    branch_id: UUID | None
    currency: str
    total_items: int
    low_stock_count: int
    reorder_count: int
    total_stock_value: Decimal
    items: list[BranchStockItemResponse]


class BranchStockThresholdUpdate(InputSchema):
    low_stock_threshold: Decimal | None = Field(
        default=None, ge=0, allow_inf_nan=False, max_digits=18, decimal_places=4
    )
    reorder_level: Decimal | None = Field(
        default=None, ge=0, allow_inf_nan=False, max_digits=18, decimal_places=4
    )


class StockCountCreate(InputSchema):
    branch_id: UUID
    ingredient_id: UUID
    counted_quantity: Decimal = Field(
        ge=0, allow_inf_nan=False, max_digits=18, decimal_places=4
    )
    note: str | None = Field(default=None, max_length=500)

    @field_validator("note")
    @classmethod
    def strip_note(cls, value: str | None) -> str | None:
        if value is None:
            return value
        normalized = value.strip()
        if not normalized:
            raise ValueError("note cannot be blank.")
        return normalized


class StockTransferCreate(InputSchema):
    from_branch_id: UUID
    to_branch_id: UUID
    ingredient_id: UUID
    quantity: Decimal = Field(
        gt=0, allow_inf_nan=False, max_digits=18, decimal_places=4
    )
    note: str | None = Field(default=None, max_length=500)

    @field_validator("note")
    @classmethod
    def strip_note(cls, value: str | None) -> str | None:
        if value is None:
            return value
        normalized = value.strip()
        if not normalized:
            raise ValueError("note cannot be blank.")
        return normalized


class StockTransferResponse(ResponseSchema):
    transfer_group_id: UUID
    out_transaction: InventoryTransactionResponse
    in_transaction: InventoryTransactionResponse
