from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.schemas.common import InputSchema, ListResponse, ResponseSchema, UpdateSchema


class Credentials(BaseModel):
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    email: str
    full_name: str | None = None
    phone: str | None = None
    email_verified: bool = False
    two_factor_enabled: bool = False
    smtp_configured: bool = False


class ProfileUpdateRequest(UpdateSchema):
    full_name: str | None = Field(default=None, max_length=160)
    phone: str | None = Field(default=None, max_length=32)

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        trimmed = value.strip()
        if not trimmed:
            return None
        if len(trimmed) < 2:
            raise ValueError("Full name must be at least 2 characters.")
        return trimmed

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str | None) -> str | None:
        if value is None:
            return None
        trimmed = value.strip()
        if not trimmed:
            return None
        if len(trimmed) < 7:
            raise ValueError("Phone number must be at least 7 characters.")
        return trimmed


class UserCreate(InputSchema):
    email: EmailStr
    password: Annotated[str, Field(min_length=12, max_length=128)]


class UserUpdate(UpdateSchema):
    email: EmailStr | None = None
    new_password: Annotated[str, Field(min_length=12, max_length=128)] | None = None


class UserEntityResponse(ResponseSchema):
    id: UUID
    email: str
    created_at: datetime
    updated_at: datetime | None


UserListResponse = ListResponse[UserEntityResponse]


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserResponse


class TwoFactorEnableResponse(UserResponse):
    recovery_codes: list[str] = Field(default_factory=list)


class RecoveryCodesResponse(BaseModel):
    recovery_codes: list[str]


class TwoFactorChallengeResponse(BaseModel):
    requires_two_factor: Literal[True] = True
    challenge_token: str
    expires_in: int
    delivery_channel: Literal["email", "recovery_code_only"] = "email"
    user: UserResponse


class OtpSendResponse(BaseModel):
    detail: str
    cooldown_seconds: int = 0


class OtpCodeVerifyRequest(BaseModel):
    code: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")


class PasswordResetRequest(BaseModel):
    email: EmailStr


class PasswordResetVerifyRequest(BaseModel):
    email: EmailStr
    code: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")


class PasswordResetVerifyResponse(BaseModel):
    reset_token: str


class PasswordResetConfirmRequest(BaseModel):
    email: EmailStr
    reset_token: str = Field(min_length=16, max_length=256)
    new_password: str = Field(min_length=12, max_length=128)


class TwoFactorVerifyRequest(BaseModel):
    challenge_token: str = Field(min_length=16, max_length=256)
    code: str = Field(min_length=6, max_length=24)

    @field_validator("code")
    @classmethod
    def validate_two_factor_code(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("Verification code is required.")
        return trimmed


class TwoFactorResendRequest(BaseModel):
    challenge_token: str = Field(min_length=16, max_length=256)


class TwoFactorDisableRequest(BaseModel):
    password: str = Field(min_length=1, max_length=128)


class MessageResponse(BaseModel):
    detail: str
