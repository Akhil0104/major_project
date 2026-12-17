from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.schemas.common import InputSchema, UpdateSchema

RoleName = Literal["owner", "manager", "analyst"]


class MembershipCreate(InputSchema):
    email: EmailStr
    role: Literal["manager", "analyst", "owner"] = Field(default="manager")
    branch_id: UUID | None = None


class MembershipUpdate(UpdateSchema):
    role: RoleName | None = None
    branch_id: UUID | None = None


class MembershipResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: UUID
    email: str
    full_name: str | None = None
    phone: str | None = None
    role: str
    branch_id: UUID | None = None
    branch_name: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
