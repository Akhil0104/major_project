from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.schemas.common import InputSchema, ListResponse, ResponseSchema, UpdateSchema


class Credentials(BaseModel):
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    email: EmailStr


class UserCreate(InputSchema):
    email: EmailStr
    password: Annotated[str, Field(min_length=12, max_length=128)]


class UserUpdate(UpdateSchema):
    email: EmailStr | None = None
    new_password: Annotated[str, Field(min_length=12, max_length=128)] | None = None


class UserEntityResponse(ResponseSchema):
    id: UUID
    email: EmailStr
    created_at: datetime
    updated_at: datetime | None


UserListResponse = ListResponse[UserEntityResponse]


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserResponse
