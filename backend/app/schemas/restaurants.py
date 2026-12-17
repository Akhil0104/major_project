from datetime import datetime
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.common import InputSchema, ListResponse, ResponseSchema, UpdateSchema


class RestaurantCreate(InputSchema):
    name: str = Field(min_length=1, max_length=160)
    timezone: str = Field(min_length=1, max_length=64)
    currency: str = Field(pattern=r"^[A-Z]{3}$")

    @field_validator("name", "timezone")
    @classmethod
    def reject_blank_values(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("This value cannot be blank.")
        return normalized

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as error:
            raise ValueError("Use a valid IANA timezone.") from error
        return value


class RestaurantResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    timezone: str
    currency: str
    role: str
    assigned_branch_id: UUID | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class RestaurantUpdate(UpdateSchema):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    timezone: str | None = Field(default=None, min_length=1, max_length=64)
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")

    @field_validator("name", "timezone")
    @classmethod
    def reject_blank_values(cls, value: str | None) -> str | None:
        if value is None:
            return value
        normalized = value.strip()
        if not normalized:
            raise ValueError("This value cannot be blank.")
        return normalized

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: str | None) -> str | None:
        if value is None:
            return value
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as error:
            raise ValueError("Use a valid IANA timezone.") from error
        return value

    @model_validator(mode="after")
    def reject_explicit_nulls(self) -> "RestaurantUpdate":
        for field_name in self.model_fields_set:
            if getattr(self, field_name) is None:
                raise ValueError(f"{field_name} cannot be null.")
        return self


class RestaurantEntityResponse(ResponseSchema):
    id: UUID
    name: str
    timezone: str
    currency: str
    created_at: datetime
    updated_at: datetime | None


RestaurantListResponse = ListResponse[RestaurantEntityResponse]


class RestaurantMembershipCreate(InputSchema):
    user_id: UUID
    role: str = Field(pattern=r"^(owner|manager|analyst)$")


class RestaurantMembershipUpdate(UpdateSchema):
    role: str | None = Field(default=None, pattern=r"^(owner|manager|analyst)$")


class RestaurantMembershipResponse(ResponseSchema):
    user_id: UUID
    restaurant_id: UUID
    role: str
    created_at: datetime | None
    updated_at: datetime | None


RestaurantMembershipListResponse = ListResponse[RestaurantMembershipResponse]
