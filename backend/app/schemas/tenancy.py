from datetime import datetime
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, field_validator, model_validator

from app.schemas.common import InputSchema, ListResponse, ResponseSchema, UpdateSchema


class BranchCreate(InputSchema):
    name: str = Field(min_length=1, max_length=160)
    timezone: str | None = Field(default=None, max_length=64)
    address: str | None = Field(default=None, max_length=320)
    phone: str | None = Field(default=None, max_length=32)

    @field_validator("name", "timezone", "address", "phone")
    @classmethod
    def strip_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return value
        normalized = value.strip()
        if not normalized:
            raise ValueError("Text values cannot be blank.")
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


class BranchUpdate(UpdateSchema):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    timezone: str | None = Field(default=None, max_length=64)
    address: str | None = Field(default=None, max_length=320)
    phone: str | None = Field(default=None, max_length=32)
    is_active: bool | None = None

    @field_validator("name", "timezone", "address", "phone")
    @classmethod
    def strip_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return value
        normalized = value.strip()
        if not normalized:
            raise ValueError("Text values cannot be blank.")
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
    def reject_null_required_fields(self) -> "BranchUpdate":
        for field_name in ("name", "is_active"):
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"{field_name} cannot be null.")
        return self


class BranchResponse(ResponseSchema):
    id: UUID
    restaurant_id: UUID
    name: str
    timezone: str | None
    address: str | None
    phone: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime | None


BranchListResponse = ListResponse[BranchResponse]


class MenuCategoryCreate(InputSchema):
    name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    display_order: int = Field(default=0, ge=0)

    @field_validator("name", "description")
    @classmethod
    def strip_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return value
        normalized = value.strip()
        if not normalized:
            raise ValueError("Text values cannot be blank.")
        return normalized


class MenuCategoryUpdate(UpdateSchema):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    display_order: int | None = Field(default=None, ge=0)
    is_active: bool | None = None

    @field_validator("name", "description")
    @classmethod
    def strip_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return value
        normalized = value.strip()
        if not normalized:
            raise ValueError("Text values cannot be blank.")
        return normalized

    @model_validator(mode="after")
    def reject_null_required_fields(self) -> "MenuCategoryUpdate":
        for field_name in ("name", "display_order", "is_active"):
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"{field_name} cannot be null.")
        return self


class MenuCategoryResponse(ResponseSchema):
    id: UUID
    restaurant_id: UUID
    name: str
    description: str | None
    display_order: int
    is_active: bool
    created_at: datetime
    updated_at: datetime | None


MenuCategoryListResponse = ListResponse[MenuCategoryResponse]
