from functools import lru_cache
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    environment: str = "development"
    api_prefix: str = "/api/v1"
    cors_origins: list[str] = ["http://localhost:5173"]
    database_url: SecretStr | None = Field(default=None, validation_alias="DATABASE_URL")
    jwt_secret: SecretStr | None = None
    access_token_minutes: int = Field(default=20, ge=1, le=1440)
    llm_base_url: str | None = None
    llm_api_key: SecretStr | None = None
    llm_model: str | None = None

    model_config = SettingsConfigDict(
        env_prefix="BIZMIND_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @field_validator("llm_base_url", "llm_model", mode="before")
    @classmethod
    def normalize_optional_llm_text(cls, value: object) -> object:
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value

    @field_validator("llm_api_key", mode="before")
    @classmethod
    def normalize_optional_llm_api_key(cls, value: object) -> object:
        if isinstance(value, SecretStr):
            return value if value.get_secret_value().strip() else None
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value

    @property
    def is_llm_provider_configured(self) -> bool:
        if not self.llm_base_url or not self.llm_model or self.llm_api_key is None:
            return False
        if not self.llm_api_key.get_secret_value().strip():
            return False
        parsed = urlsplit(self.llm_base_url.strip())
        return parsed.scheme in {"http", "https"} and bool(parsed.netloc)

    @field_validator("environment")
    @classmethod
    def validate_environment(cls, value: str) -> str:
        normalized = value.casefold()
        if normalized not in {"development", "test", "staging", "production"}:
            raise ValueError("BIZMIND_ENV must be development, test, staging, or production.")
        return normalized

    @model_validator(mode="after")
    def validate_settings(self) -> "Settings":
        if self.environment.casefold() == "production":
            database_url = (
                self.database_url.get_secret_value()
                if self.database_url is not None
                else ""
            )
            if not database_url.startswith("postgresql+psycopg://"):
                raise ValueError(
                    "Production DATABASE_URL must use the postgresql+psycopg driver."
                )

            jwt_secret = (
                self.jwt_secret.get_secret_value() if self.jwt_secret is not None else ""
            )
            if len(jwt_secret) < 32:
                raise ValueError(
                    "Production BIZMIND_JWT_SECRET must contain at least 32 characters."
                )

            if not self.cors_origins or any(
                origin == "*"
                or urlsplit(origin).scheme != "https"
                or not urlsplit(origin).netloc
                or urlsplit(origin).path
                or urlsplit(origin).query
                or urlsplit(origin).fragment
                for origin in self.cors_origins
            ):
                raise ValueError(
                    "Production BIZMIND_CORS_ORIGINS must contain HTTPS origins only."
                )

        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
