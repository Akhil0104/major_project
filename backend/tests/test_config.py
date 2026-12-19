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
    "database_url",
    [
        "postgres://user:pass@db.example/bizmind",
        "postgresql://user:pass@db.example/bizmind",
    ],
)
def test_production_settings_normalize_render_postgresql_urls(database_url: str) -> None:
    settings = Settings(
        _env_file=None,
        environment="production",
        database_url=SecretStr(database_url),
        jwt_secret=SecretStr("a" * 32),
        cors_origins=["https://app.example.com"],
    )

    assert settings.database_url is not None
    assert settings.database_url.get_secret_value().startswith("postgresql+psycopg://")


@pytest.mark.parametrize(
    "overrides",
    [
        {
            "database_url": SecretStr("sqlite:///bizmind.db"),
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


def test_production_settings_require_jwt_secret() -> None:
    with pytest.raises(ValidationError, match="BIZMIND_JWT_SECRET"):
        Settings(
            _env_file=None,
            environment="production",
            database_url=SecretStr("postgresql+psycopg://user:pass@db.example/bizmind"),
            cors_origins=["https://app.example.com"],
        )


def test_production_settings_require_database_url() -> None:
    with pytest.raises(ValidationError, match="DATABASE_URL"):
        Settings(
            _env_file=None,
            environment="production",
            jwt_secret=SecretStr("a" * 32),
            cors_origins=["https://app.example.com"],
        )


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


def test_cors_origins_accepts_comma_separated_and_json_strings() -> None:
    comma_separated = Settings(
        _env_file=None,
        environment="production",
        database_url=SecretStr("postgresql+psycopg://user:pass@db.example/bizmind"),
        jwt_secret=SecretStr("a" * 32),
        cors_origins="https://app.example.com, https://admin.example.com",
    )
    assert comma_separated.cors_origins == [
        "https://app.example.com",
        "https://admin.example.com",
    ]

    json_array = Settings(
        _env_file=None,
        environment="production",
        database_url=SecretStr("postgresql+psycopg://user:pass@db.example/bizmind"),
        jwt_secret=SecretStr("a" * 32),
        cors_origins='["https://app.example.com"]',
    )
    assert json_array.cors_origins == ["https://app.example.com"]


@pytest.mark.parametrize(
    ("raw_value", "expected"),
    [
        ("https://app.example.com", ["https://app.example.com"]),
        (
            "https://app.example.com, https://admin.example.com",
            ["https://app.example.com", "https://admin.example.com"],
        ),
        ('["https://app.example.com"]', ["https://app.example.com"]),
    ],
)
def test_cors_origins_env_var_accepts_plain_csv_and_json(
    monkeypatch: pytest.MonkeyPatch,
    raw_value: str,
    expected: list[str],
) -> None:
    monkeypatch.setenv("BIZMIND_ENVIRONMENT", "production")
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@db.example/bizmind")
    monkeypatch.setenv("BIZMIND_JWT_SECRET", "a" * 32)
    monkeypatch.setenv("BIZMIND_CORS_ORIGINS", raw_value)

    settings = Settings(_env_file=None)
    assert settings.cors_origins == expected


def test_default_cors_origins_include_local_and_deployed_web_frontend(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("BIZMIND_CORS_ORIGINS", raising=False)
    settings = Settings(_env_file=None)
    assert "http://localhost:5173" in settings.cors_origins
    assert "https://bizmind-web.onrender.com" in settings.cors_origins
    assert "*" not in settings.cors_origins


def test_production_rejects_local_ollama_as_configured_llm_provider() -> None:
    local_in_prod = Settings(
        _env_file=None,
        environment="production",
        database_url=SecretStr("postgresql+psycopg://user:pass@db.example/bizmind"),
        jwt_secret=SecretStr("a" * 32),
        cors_origins=["https://app.example.com"],
        llm_base_url="http://localhost:11434/v1",
        llm_model="qwen3:8b",
        llm_api_key=SecretStr("ollama"),
    )
    assert local_in_prod.is_llm_provider_configured is False

    remote_in_prod = Settings(
        _env_file=None,
        environment="production",
        database_url=SecretStr("postgresql+psycopg://user:pass@db.example/bizmind"),
        jwt_secret=SecretStr("a" * 32),
        cors_origins=["https://app.example.com"],
        llm_base_url="https://llm.example.com/v1",
        llm_model="qwen3:8b",
        llm_api_key=SecretStr("remote-key"),
    )
    assert remote_in_prod.is_llm_provider_configured is True
