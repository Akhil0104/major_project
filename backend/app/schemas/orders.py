from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from app.schemas.common import InputSchema, ListResponse, ResponseSchema, UpdateSchema


class CustomerCreate(InputSchema):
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


class CustomerUpdate(UpdateSchema):
    name: str | None = Field(default=None, min_length=1, max_length=160)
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

    @model_validator(mode="after")
    def reject_null_required_fields(self) -> "CustomerUpdate":
        if "name" in self.model_fields_set and self.name is None:
            raise ValueError("name cannot be null.")
        return self


class CustomerResponse(ResponseSchema):
    id: UUID
    restaurant_id: UUID
    name: str
    email: EmailStr | None
    phone: str | None
    created_at: datetime
    updated_at: datetime


CustomerListResponse = ListResponse[CustomerResponse]


class OrderItemCreate(InputSchema):
    menu_item_id: UUID
    quantity: Decimal = Field(gt=0, max_digits=18, decimal_places=4)
    discount_amount: Decimal = Field(default=Decimal("0"), ge=0, max_digits=18, decimal_places=4)
    tax_amount: Decimal = Field(default=Decimal("0"), ge=0, max_digits=18, decimal_places=4)


class OrderItemUpdate(UpdateSchema):
    quantity: Decimal | None = Field(default=None, gt=0, max_digits=18, decimal_places=4)
    discount_amount: Decimal | None = Field(
        default=None, ge=0, max_digits=18, decimal_places=4
    )
    tax_amount: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=4)

    @model_validator(mode="after")
    def reject_null_required_fields(self) -> "OrderItemUpdate":
        for field_name in ("quantity", "discount_amount", "tax_amount"):
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"{field_name} cannot be null.")
        return self


class OrderItemResponse(ResponseSchema):
    id: UUID
    restaurant_id: UUID
    order_id: UUID
    menu_item_id: UUID
    item_name: str
    quantity: Decimal
    unit_price: Decimal
    discount_amount: Decimal
    tax_amount: Decimal
    line_subtotal: Decimal = Decimal("0")
    line_total: Decimal = Decimal("0")
    created_at: datetime


OrderItemListResponse = ListResponse[OrderItemResponse]


class OrderCreate(InputSchema):
    branch_id: UUID
    customer_id: UUID | None = None
    order_number: str | None = Field(default=None, max_length=40)
    source: Literal["pos", "online", "manual"] = "pos"
    business_date: date
    items: list[OrderItemCreate] = Field(min_length=1, max_length=100)

    @field_validator("order_number")
    @classmethod
    def strip_order_number(cls, value: str | None) -> str | None:
        if value is None:
            return value
        normalized = value.strip()
        if not normalized:
            raise ValueError("order_number cannot be blank.")
        return normalized


class OrderUpdate(UpdateSchema):
    customer_id: UUID | None = None
    order_number: str | None = Field(default=None, max_length=40)

    @field_validator("order_number")
    @classmethod
    def strip_order_number(cls, value: str | None) -> str | None:
        if value is None:
            return value
        normalized = value.strip()
        if not normalized:
            raise ValueError("order_number cannot be blank.")
        return normalized


class OrderCancelRequest(InputSchema):
    reason: str | None = Field(default=None, max_length=255)

    @field_validator("reason")
    @classmethod
    def strip_reason(cls, value: str | None) -> str | None:
        if value is None:
            return value
        normalized = value.strip()
        return normalized or None


class OrderResponse(ResponseSchema):
    id: UUID
    restaurant_id: UUID
    branch_id: UUID
    branch_name: str | None = None
    customer_id: UUID | None
    customer_name: str | None = None
    order_number: str | None
    currency: str
    status: Literal["open", "completed", "cancelled"]
    source: Literal["pos", "online", "manual"]
    business_date: date
    ordered_at: datetime
    completed_at: datetime | None
    cancelled_at: datetime | None = None
    cancellation_reason: str | None = None
    created_at: datetime
    updated_at: datetime
    subtotal: Decimal = Decimal("0")
    discount_total: Decimal = Decimal("0")
    tax_total: Decimal = Decimal("0")
    total_amount: Decimal = Decimal("0")
    items: list[OrderItemResponse]


OrderListResponse = ListResponse[OrderResponse]


class DailyOrderMetric(BaseModel):
    business_date: date
    order_count: int
    revenue: Decimal


class CategorySalesMetric(BaseModel):
    category_id: UUID | None
    category_name: str
    units_sold: Decimal
    revenue: Decimal
    net_revenue: Decimal = Decimal("0")


class OrderSummaryResponse(BaseModel):
    restaurant_id: UUID
    branch_id: UUID | None = None
    start_date: date
    end_date: date
    currency: str
    open_orders: int
    completed_orders: int
    cancelled_orders: int
    total_orders: int
    completed_revenue: Decimal
    net_revenue: Decimal = Decimal("0")
    discount_total: Decimal = Decimal("0")
    tax_total: Decimal = Decimal("0")
    average_order_value: Decimal | None
    daily_counts: list[DailyOrderMetric]
    category_sales: list[CategorySalesMetric]


class AuditRecordResponse(ResponseSchema):
    id: UUID
    restaurant_id: UUID | None
    actor_id: UUID | None
    actor_email_snapshot: str | None
    entity_type: str
    entity_id: UUID
    action: str
    changes: dict[str, object] | None
    occurred_at: datetime


AuditListResponse = ListResponse[AuditRecordResponse]
