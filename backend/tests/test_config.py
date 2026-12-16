import pytest
from pydantic import SecretStr, ValidationError

from app.core.config import Settings


def test_production_settings_accept_secure_database_auth_and_cors() -> None:
    settings = Settings(
        environment="production",
        database_url=SecretStr("postgresql+psycopg://user:pass@db.example/bizmind"),
        jwt_secret=SecretStr("a" * 32),
        cors_origins=["https://app.example.com"],
    )

    assert settings.environment == "production"


@pytest.mark.parametrize(
    "overrides",
    [
        {
            "database_url": SecretStr("postgresql://user:pass@db.example/bizmind"),
            "jwt_secret": SecretStr("a" * 32),
            "cors_origins": ["https://app.example.com"],
        },
        {
            "database_url": SecretStr("postgresql+psycopg://user:pass@db.example/bizmind"),
            "jwt_secret": SecretStr("too-short"),
            "cors_origins": ["https://app.example.com"],
        },
        {
            "database_url": SecretStr("postgresql+psycopg://user:pass@db.example/bizmind"),
            "jwt_secret": SecretStr("a" * 32),
            "cors_origins": ["*"],
        },
        {
            "database_url": SecretStr("postgresql+psycopg://user:pass@db.example/bizmind"),
            "jwt_secret": SecretStr("a" * 32),
            "cors_origins": ["https://app.example.com/"],
        },
    ],
)
def test_production_settings_reject_unsafe_configuration(overrides) -> None:
    with pytest.raises(ValidationError):
        Settings(environment="production", **overrides)


def test_unknown_environment_name_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, environment="prod")


def test_llm_provider_configuration_requires_complete_http_settings() -> None:
    empty = Settings(
        _env_file=None,
        llm_base_url="   ",
        llm_model="",
        llm_api_key=SecretStr("   "),
    )
    assert empty.llm_base_url is None
    assert empty.llm_model is None
    assert empty.llm_api_key is None
    assert empty.is_llm_provider_configured is False

    localhost_only = Settings(
        _env_file=None,
        llm_base_url="http://localhost:11434/v1",
    )
    assert localhost_only.is_llm_provider_configured is False

    invalid_scheme = Settings(
        _env_file=None,
        llm_base_url="ftp://llm.example.invalid/v1",
        llm_model="test-model",
        llm_api_key=SecretStr("test-key"),
    )
    assert invalid_scheme.is_llm_provider_configured is False

    valid = Settings(
        _env_file=None,
        llm_base_url=" https://llm.example.invalid/v1 ",
        llm_model=" test-model ",
        llm_api_key=SecretStr("test-key"),
    )
    assert valid.llm_base_url == "https://llm.example.invalid/v1"
    assert valid.llm_model == "test-model"
    assert valid.is_llm_provider_configured is True
