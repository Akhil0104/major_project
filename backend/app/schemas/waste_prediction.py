from datetime import date
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator


class WasteDailyObservationResponse(BaseModel):
    status: str
    observation_id: UUID


class WasteDailyObservationInput(BaseModel):
    business_date: date
    item_name: str = Field(min_length=1, max_length=160)
    prepared_quantity: Decimal = Field(ge=0, max_digits=18, decimal_places=4)
    discarded_quantity: Decimal = Field(ge=0, max_digits=18, decimal_places=4)

    @field_validator("item_name")
    @classmethod
    def normalize_item_name(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("item_name cannot be blank.")
        return normalized

    @model_validator(mode="after")
    def discarded_cannot_exceed_prepared(self) -> "WasteDailyObservationInput":
        if self.discarded_quantity > self.prepared_quantity:
            raise ValueError("discarded_quantity cannot exceed prepared_quantity.")
        return self


class PreparationSuggestion(BaseModel):
    item_name: str
    forecast_date: date
    status: str
    expected_demand: Decimal | None
    historical_waste_rate: Decimal | None
    suggested_preparation_quantity: Decimal | None
    expected_discard_quantity: Decimal | None
    observation_days: int
    explanation: str


class WastePredictionResponse(BaseModel):
    forecast_run_id: UUID
    minimum_observation_days: int
    suggestions: list[PreparationSuggestion]
