from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, EmailStr, Field, field_validator

from app.schemas.common import InputSchema, ListResponse, ResponseSchema, UpdateSchema


class SupplierCreate(InputSchema):
    name: str = Field(min_length=1, max_length=160)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=32)

    @field_validator("name", "phone")
    @classmethod
    def strip_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return value
        normalized = value.strip()
        if not normalized:
            raise ValueError("Text values cannot be blank.")
        return normalized


class SupplierUpdate(UpdateSchema):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=32)
    is_active: bool | None = None

    @field_validator("name", "phone")
    @classmethod
    def strip_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return value
        normalized = value.strip()
        if not normalized:
            raise ValueError("Text values cannot be blank.")
        return normalized


class SupplierResponse(ResponseSchema):
    id: UUID
    restaurant_id: UUID
    name: str
    email: str | None
    phone: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


SupplierListResponse = ListResponse[SupplierResponse]


class SupplierIngredientCreate(InputSchema):
    ingredient_id: UUID
    supplier_sku: str | None = Field(default=None, max_length=64)
    purchase_unit: str | None = Field(default=None, max_length=32)
    unit_price: Decimal = Field(ge=0, allow_inf_nan=False, max_digits=18, decimal_places=4)
    min_order_quantity: Decimal = Field(
        default=Decimal("1.0000"),
        gt=0,
        allow_inf_nan=False,
        max_digits=18,
        decimal_places=4,
    )
    lead_time_days: int = Field(default=1, ge=0, le=365)
    is_preferred: bool = False

    @field_validator("supplier_sku", "purchase_unit")
    @classmethod
    def strip_optional_sku_or_unit(cls, value: str | None) -> str | None:
        if value is None:
            return value
        normalized = value.strip()
        return normalized or None


class SupplierIngredientUpdate(UpdateSchema):
    supplier_sku: str | None = Field(default=None, max_length=64)
    purchase_unit: str | None = Field(default=None, max_length=32)
    unit_price: Decimal | None = Field(
        default=None, ge=0, allow_inf_nan=False, max_digits=18, decimal_places=4
    )
    min_order_quantity: Decimal | None = Field(
        default=None, gt=0, allow_inf_nan=False, max_digits=18, decimal_places=4
    )
    lead_time_days: int | None = Field(default=None, ge=0, le=365)
    is_preferred: bool | None = None

    @field_validator("supplier_sku", "purchase_unit")
    @classmethod
    def strip_optional_sku_or_unit(cls, value: str | None) -> str | None:
        if value is None:
            return value
        normalized = value.strip()
        return normalized or None


class SupplierIngredientResponse(ResponseSchema):
    id: UUID
    restaurant_id: UUID
    supplier_id: UUID
    ingredient_id: UUID
    supplier_sku: str | None
    purchase_unit: str | None
    unit_price: Decimal
    min_order_quantity: Decimal
    lead_time_days: int
    is_preferred: bool
    created_at: datetime
    updated_at: datetime
    supplier_name: str | None = None
    ingredient_name: str | None = None
    ingredient_unit: str | None = None


SupplierIngredientListResponse = ListResponse[SupplierIngredientResponse]


class PurchaseOrderItemCreate(InputSchema):
    ingredient_id: UUID
    quantity_ordered: Decimal = Field(gt=0, max_digits=18, decimal_places=4)
    unit_cost: Decimal = Field(ge=0, max_digits=18, decimal_places=4)


class PurchaseOrderItemUpdate(UpdateSchema):
    quantity_ordered: Decimal | None = Field(
        default=None, gt=0, max_digits=18, decimal_places=4
    )
    unit_cost: Decimal | None = Field(
        default=None, ge=0, max_digits=18, decimal_places=4
    )


class PurchaseOrderItemResponse(ResponseSchema):
    id: UUID
    restaurant_id: UUID
    purchase_order_id: UUID
    ingredient_id: UUID
    quantity_ordered: Decimal
    unit_cost: Decimal
    created_at: datetime
    ingredient_name: str | None = None
    unit: str | None = None
    quantity_received: Decimal = Decimal("0.0000")
    remaining_quantity: Decimal = Decimal("0.0000")


PurchaseOrderItemListResponse = ListResponse[PurchaseOrderItemResponse]


class PurchaseOrderCreate(InputSchema):
    branch_id: UUID
    supplier_id: UUID
    expected_at: AwareDatetime | None = None
    tax_amount: Decimal = Field(
        default=Decimal("0.0000"), ge=0, allow_inf_nan=False, max_digits=18, decimal_places=4
    )
    payment_status: Literal["unpaid", "partial", "paid"] = "unpaid"
    notes: str | None = Field(default=None, max_length=1000)
    items: list[PurchaseOrderItemCreate] = Field(min_length=1, max_length=100)

    @field_validator("notes")
    @classmethod
    def strip_notes(cls, value: str | None) -> str | None:
        if value is None:
            return value
        normalized = value.strip()
        if not normalized:
            raise ValueError("notes cannot be blank.")
        return normalized


class PurchaseOrderUpdate(UpdateSchema):
    expected_at: AwareDatetime | None = None
    tax_amount: Decimal | None = Field(
        default=None, ge=0, allow_inf_nan=False, max_digits=18, decimal_places=4
    )
    payment_status: Literal["unpaid", "partial", "paid"] | None = None
    notes: str | None = Field(default=None, max_length=1000)
    items: list[PurchaseOrderItemCreate] | None = Field(
        default=None, min_length=1, max_length=100
    )

    @field_validator("notes")
    @classmethod
    def strip_notes(cls, value: str | None) -> str | None:
        if value is None:
            return value
        normalized = value.strip()
        return normalized or None


class PurchaseOrderRejectRequest(InputSchema):
    reason: str = Field(min_length=1, max_length=500)

    @field_validator("reason")
    @classmethod
    def strip_reason(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Rejection reason cannot be blank.")
        return normalized


class PurchaseOrderResponse(ResponseSchema):
    id: UUID
    restaurant_id: UUID
    branch_id: UUID
    supplier_id: UUID
    status: Literal[
        "draft",
        "pending_approval",
        "approved",
        "rejected",
        "submitted",
        "ordered",
        "partially_received",
        "received",
        "cancelled",
    ]
    currency: str
    tax_amount: Decimal = Decimal("0.0000")
    payment_status: Literal["unpaid", "partial", "paid"] = "unpaid"
    ordered_at: datetime
    expected_at: datetime | None
    received_at: datetime | None
    approved_at: datetime | None = None
    rejection_reason: str | None = None
    notes: str | None
    created_at: datetime
    updated_at: datetime
    items: list[PurchaseOrderItemResponse]
    branch_name: str | None = None
    supplier_name: str | None = None
    total_ordered_cost: Decimal = Decimal("0.0000")
    total_amount: Decimal = Decimal("0.0000")


PurchaseOrderListResponse = ListResponse[PurchaseOrderResponse]


class PurchaseOrderReceiveItem(InputSchema):
    purchase_order_item_id: UUID
    quantity_received: Decimal = Field(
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


class PurchaseOrderReceiveRequest(InputSchema):
    items: list[PurchaseOrderReceiveItem] = Field(min_length=1, max_length=100)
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


class SupplierSpendSummary(ResponseSchema):
    supplier_id: UUID
    supplier_name: str
    po_count: int
    ordered_spend: Decimal
    received_spend: Decimal
    delivered_count: int
    on_time_count: int


class BranchSpendSummary(ResponseSchema):
    branch_id: UUID
    branch_name: str
    po_count: int
    ordered_spend: Decimal


class IngredientSpendSummary(ResponseSchema):
    ingredient_id: UUID
    ingredient_name: str
    unit: str
    quantity_ordered: Decimal
    total_cost: Decimal


class ProcurementAnalyticsResponse(ResponseSchema):
    restaurant_id: UUID
    branch_id: UUID | None
    currency: str
    total_po_count: int
    open_po_count: int
    partially_received_count: int
    received_po_count: int
    total_ordered_spend: Decimal
    total_received_spend: Decimal
    by_supplier: list[SupplierSpendSummary]
    by_branch: list[BranchSpendSummary]
    by_ingredient: list[IngredientSpendSummary]


class ReorderSuggestionItem(ResponseSchema):
    ingredient_id: UUID
    ingredient_name: str
    unit: str
    current_stock: Decimal
    on_order_quantity: Decimal
    forecast_requirement: Decimal
    reorder_level: Decimal | None
    suggested_quantity: Decimal
    preferred_supplier_id: UUID | None
    preferred_supplier_name: str | None
    unit_price: Decimal
    estimated_cost: Decimal
    lead_time_days: int | None


class ReorderSuggestionsResponse(ResponseSchema):
    restaurant_id: UUID
    branch_id: UUID
    currency: str
    forecast_run_id: UUID | None
    horizon_days: int | None
    items: list[ReorderSuggestionItem]
