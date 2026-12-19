import json
from functools import lru_cache
from typing import Annotated
from urllib.parse import urlsplit

from pydantic import AliasChoices, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError


class Settings(BaseSettings):
    environment: str = "development"
    api_prefix: str = "/api/v1"
    cors_origins: Annotated[list[str], NoDecode] = [
        "http://localhost:5173",
        "https://bizmind-web.onrender.com",
    ]
    database_url: SecretStr | None = Field(default=None, validation_alias="DATABASE_URL")
    jwt_secret: SecretStr | None = None
    access_token_minutes: int = Field(default=20, ge=1, le=1440)
    refresh_token_days: int = Field(default=14, ge=1, le=90)
    llm_base_url: str | None = None
    llm_api_key: SecretStr | None = None
    llm_model: str | None = None
    smtp_host: str | None = Field(
        default=None,
        validation_alias=AliasChoices("BIZMIND_SMTP_HOST", "MAIL_SERVER"),
    )
    smtp_port: int = Field(
        default=587,
        ge=1,
        le=65535,
        validation_alias=AliasChoices("BIZMIND_SMTP_PORT", "MAIL_PORT"),
    )
    smtp_username: str | None = Field(
        default=None,
        validation_alias=AliasChoices("BIZMIND_SMTP_USERNAME", "MAIL_USERNAME"),
    )
    smtp_password: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices("BIZMIND_SMTP_PASSWORD", "MAIL_PASSWORD"),
    )
    smtp_from: str | None = Field(
        default=None,
        validation_alias=AliasChoices("BIZMIND_SMTP_FROM", "MAIL_FROM"),
    )
    smtp_use_tls: bool = Field(
        default=True,
        validation_alias=AliasChoices("BIZMIND_SMTP_USE_TLS", "MAIL_STARTTLS"),
    )
    otp_expiry_minutes: int = Field(default=5, ge=1, le=30)
    otp_max_attempts: int = Field(default=5, ge=1, le=20)
    otp_resend_cooldown_seconds: int = Field(default=60, ge=0, le=600)
    otp_rate_limit_per_hour: int = Field(default=10, ge=1, le=100)
    auto_enable_two_factor_on_register: bool = False

    model_config = SettingsConfigDict(
        env_prefix="BIZMIND_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: object) -> object:
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                return []
            if stripped.startswith("["):
                return json.loads(stripped)
            return [origin.strip() for origin in stripped.split(",") if origin.strip()]
        return value

    @field_validator("database_url", mode="before")
    @classmethod
    def normalize_postgresql_driver(cls, value: object) -> object:
        if isinstance(value, SecretStr):
            raw_url = value.get_secret_value()
        elif isinstance(value, str):
            raw_url = value
        else:
            return value

        try:
            parsed_url = make_url(raw_url)
        except ArgumentError:
            return value

        if parsed_url.drivername in {"postgres", "postgresql"}:
            return SecretStr(
                parsed_url.set(drivername="postgresql+psycopg").render_as_string(
                    hide_password=False
                )
            )
        return value

    @field_validator(
        "llm_base_url", "llm_model", "smtp_host", "smtp_username", "smtp_from", mode="before"
    )
    @classmethod
    def normalize_optional_llm_text(cls, value: object) -> object:
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value

    @field_validator("llm_api_key", "smtp_password", mode="before")
    @classmethod
    def normalize_optional_llm_api_key(cls, value: object) -> object:
        if isinstance(value, SecretStr):
            return value if value.get_secret_value().strip() else None
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value

    @property
    def is_smtp_configured(self) -> bool:
        return bool(self.smtp_host and self.smtp_from)

    @property
    def is_llm_provider_configured(self) -> bool:
        if not self.llm_base_url or not self.llm_model or self.llm_api_key is None:
            return False
        if not self.llm_api_key.get_secret_value().strip():
            return False
        parsed = urlsplit(self.llm_base_url.strip())
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            return False
        if self.environment == "production" and _is_local_llm_host(parsed.hostname):
            return False
        return True

    @field_validator("environment")
    @classmethod
    def validate_environment(cls, value: str) -> str:
        normalized = value.casefold()
        if normalized not in {"development", "test", "staging", "production"}:
            raise ValueError(
                "BIZMIND_ENVIRONMENT must be development, test, staging, or production."
            )
        return normalized

    @model_validator(mode="after")
    def validate_settings(self) -> "Settings":
        if self.environment == "production":
            database_url = self.database_url.get_secret_value() if self.database_url else ""
            if not database_url:
                raise ValueError("Production DATABASE_URL must be configured.")
            try:
                parsed_database_url = make_url(database_url)
            except ArgumentError:
                raise ValueError(
                    "Production DATABASE_URL must be a valid PostgreSQL URL using psycopg."
                ) from None
            if parsed_database_url.drivername != "postgresql+psycopg":
                raise ValueError(
                    "Production DATABASE_URL must use PostgreSQL with the psycopg driver."
                )

            jwt_secret = self.jwt_secret.get_secret_value() if self.jwt_secret else ""
            if len(jwt_secret) < 32:
                raise ValueError(
                    "Production BIZMIND_JWT_SECRET must be configured and contain at least "
                    "32 characters."
                )

            if not self.cors_origins or any(
                not _is_valid_https_origin(origin) for origin in self.cors_origins
            ):
                raise ValueError("Production BIZMIND_CORS_ORIGINS must contain HTTPS origins only.")

        return self


def _is_local_llm_host(hostname: str | None) -> bool:
    if not hostname:
        return False
    return hostname.casefold() in {"localhost", "127.0.0.1", "::1", "0.0.0.0"}


def _is_valid_https_origin(origin: str) -> bool:
    try:
        parsed = urlsplit(origin)
        parsed.port
    except ValueError:
        return False

    return (
        parsed.scheme == "https"
        and bool(parsed.hostname)
        and parsed.username is None
        and parsed.password is None
        and "*" not in parsed.netloc
        and not parsed.path
        and not parsed.query
        and not parsed.fragment
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
