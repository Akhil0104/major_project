from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class InventoryAlertResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    restaurant_id: UUID
    branch_id: UUID
    branch_name: str | None = None
    ingredient_id: UUID
    ingredient_name: str
    unit: str
    current_quantity: Decimal
    alert_level: Literal["LOW_STOCK_WARNING", "CRITICAL_STOCK", "OUT_OF_STOCK"]
    severity: Literal["warning", "critical"]
    status: Literal["open", "resolved"]
    is_read: bool
    read_at: datetime | None = None
    triggered_at: datetime
    updated_at: datetime
    resolved_at: datetime | None = None


class InventoryAlertListResponse(BaseModel):
    items: list[InventoryAlertResponse]
    open_count: int
    unread_count: int
