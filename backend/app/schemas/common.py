from __future__ import annotations

from pydantic import BaseModel, ConfigDict, model_validator


class InputSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")


class UpdateSchema(InputSchema):
    @model_validator(mode="after")
    def require_at_least_one_change(self):
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided.")
        return self


class ResponseSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")


class ListResponse[T](BaseModel):
    items: list[T]
