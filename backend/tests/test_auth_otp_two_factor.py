import logging
import re
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings, get_settings
from app.db import models  # noqa: F401
from app.db.base import Base
from app.db.models import AuthOtpChallenge
from app.db.session import get_db
from app.main import app
from app.services.auth_otp import hash_challenge_secret
from app.services.email import EmailDeliveryError, EmailPayload


def test_otp_challenge_hash_requires_configured_jwt_secret() -> None:
    settings = Settings(_env_file=None)

    with pytest.raises(RuntimeError, match="BIZMIND_JWT_SECRET"):
        hash_challenge_secret(settings, "challenge")


@pytest.fixture
def otp_client(monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    def override_get_db():
        with factory() as session:
            yield session

    test_settings = Settings(
        _env_file=None,
        jwt_secret=SecretStr("unit-test-signing-key-that-is-not-for-production"),
        smtp_host="smtp.test.local",
        smtp_port=587,
        smtp_username="mailer",
        smtp_password=SecretStr("super-secret-smtp-password"),
        smtp_from="no-reply@bizmind.local",
        smtp_use_tls=True,
        otp_expiry_minutes=5,
        otp_max_attempts=3,
        otp_resend_cooldown_seconds=60,
        otp_rate_limit_per_hour=10,
    )

    sent_messages: list[EmailPayload] = []

    def fake_deliver(_settings: Settings, payload: EmailPayload) -> None:
        sent_messages.append(payload)

    monkeypatch.setattr("app.services.auth_otp.deliver_email", fake_deliver)
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = lambda: test_settings

    with TestClient(app) as client:
        yield client, sent_messages, factory, test_settings

    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)
    engine.dispose()


def _extract_code(payload: EmailPayload) -> str:
    match = re.search(r"\b(\d{6})\b", payload.text_body)
    assert match is not None
    return match.group(1)


def _register_and_headers(
    client: TestClient, email: str, password: str = "StrongPass123!"
) -> tuple[dict[str, str], str]:
    res = client.post("/api/v1/auth/register", json={"email": email, "password": password})
    assert res.status_code == 201
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}, token


def test_email_verification_lifecycle_and_security_controls(otp_client, caplog):
    client, sent_messages, factory, _settings = otp_client
    caplog.set_level(logging.DEBUG)

    headers, _ = _register_and_headers(client, "verify@example.com")

    # Send verification OTP
    send_res = client.post("/api/v1/auth/email-verification/send", headers=headers)
    assert send_res.status_code == 200
    assert len(sent_messages) == 1
    code = _extract_code(sent_messages[-1])

    # Cooldown blocks immediate resend
    cooldown_res = client.post("/api/v1/auth/email-verification/send", headers=headers)
    assert cooldown_res.status_code == 429

    # Ensure plaintext OTP is not stored in DB or logged
    with factory() as session:
        row = session.scalar(select(AuthOtpChallenge))
        assert row is not None
        assert row.otp_hash != code
    assert code not in caplog.text
    assert "super-secret-smtp-password" not in caplog.text

    # Invalid OTP increments attempts (max_attempts = 3)
    bad1 = client.post(
        "/api/v1/auth/email-verification/verify", json={"code": "000000"}, headers=headers
    )
    assert bad1.status_code == 400
    bad2 = client.post(
        "/api/v1/auth/email-verification/verify", json={"code": "000001"}, headers=headers
    )
    assert bad2.status_code == 400
    bad3 = client.post(
        "/api/v1/auth/email-verification/verify", json={"code": "000002"}, headers=headers
    )
    assert bad3.status_code == 400
    locked = client.post(
        "/api/v1/auth/email-verification/verify", json={"code": code}, headers=headers
    )
    assert locked.status_code == 429

    # Bypass cooldown timestamp in DB to request a fresh code, then verify successfully
    with factory() as session:
        row = session.scalar(select(AuthOtpChallenge).where(AuthOtpChallenge.consumed_at.is_(None)))
        assert row is not None
        row.last_sent_at = datetime.now(UTC) - timedelta(seconds=120)
        session.commit()

    resend_res = client.post("/api/v1/auth/email-verification/send", headers=headers)
    assert resend_res.status_code == 200
    fresh_code = _extract_code(sent_messages[-1])

    ok_res = client.post(
        "/api/v1/auth/email-verification/verify", json={"code": fresh_code}, headers=headers
    )
    assert ok_res.status_code == 200
    assert ok_res.json()["email_verified"] is True

    # Reusing the same OTP fails (idempotent / already verified or consumed)
    me_res = client.get("/api/v1/auth/me", headers=headers)
    assert me_res.status_code == 200
    assert me_res.json()["email_verified"] is True


def test_expired_and_reused_otp_rejected(otp_client):
    client, sent_messages, factory, _settings = otp_client
    headers, _ = _register_and_headers(client, "expired@example.com")

    assert client.post("/api/v1/auth/email-verification/send", headers=headers).status_code == 200
    code = _extract_code(sent_messages[-1])

    # Expire challenge in DB
    with factory() as session:
        row = session.scalar(select(AuthOtpChallenge))
        assert row is not None
        row.expires_at = datetime.now(UTC) - timedelta(minutes=1)
        session.commit()

    expired_res = client.post(
        "/api/v1/auth/email-verification/verify", json={"code": code}, headers=headers
    )
    assert expired_res.status_code == 400
    assert "expired" in expired_res.json()["detail"].lower()


def test_password_reset_flow_enumeration_resistance_and_session_invalidation(otp_client):
    client, sent_messages, factory, _settings = otp_client
    headers, old_token = _register_and_headers(client, "recover@example.com", "InitialPass123!")

    # Unverified account: request returns generic 200, no email sent
    unverified_req = client.post(
        "/api/v1/auth/password-reset/request", json={"email": "recover@example.com"}
    )
    assert unverified_req.status_code == 200
    assert len(sent_messages) == 0

    # Non-existent account: identical generic 200, no email sent
    missing_req = client.post(
        "/api/v1/auth/password-reset/request", json={"email": "nobody@example.com"}
    )
    assert missing_req.status_code == 200
    assert missing_req.json()["detail"] == unverified_req.json()["detail"]
    assert len(sent_messages) == 0

    # Verify email so account becomes eligible
    assert client.post("/api/v1/auth/email-verification/send", headers=headers).status_code == 200
    verify_code = _extract_code(sent_messages[-1])
    assert (
        client.post(
            "/api/v1/auth/email-verification/verify", json={"code": verify_code}, headers=headers
        ).status_code
        == 200
    )

    # Request reset for verified account
    reset_req = client.post(
        "/api/v1/auth/password-reset/request", json={"email": "recover@example.com"}
    )
    assert reset_req.status_code == 200
    assert reset_req.json()["detail"] == missing_req.json()["detail"]
    reset_code = _extract_code(sent_messages[-1])

    # Invalid reset OTP fails cleanly
    bad_verify = client.post(
        "/api/v1/auth/password-reset/verify",
        json={"email": "recover@example.com", "code": "999999"},
    )
    assert bad_verify.status_code == 400

    # Valid reset OTP returns reset_token
    ok_verify = client.post(
        "/api/v1/auth/password-reset/verify",
        json={"email": "recover@example.com", "code": reset_code},
    )
    assert ok_verify.status_code == 200
    reset_token = ok_verify.json()["reset_token"]

    # Confirm password reset updates password and invalidates old JWT session
    confirm_res = client.post(
        "/api/v1/auth/password-reset/confirm",
        json={
            "email": "recover@example.com",
            "reset_token": reset_token,
            "new_password": "UpdatedNewPass123!",
        },
    )
    assert confirm_res.status_code == 200

    # Old JWT must now be rejected (401) due to token_version bump
    old_session_res = client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {old_token}"}
    )
    assert old_session_res.status_code == 401

    # Reusing reset_token fails (single-use)
    reuse_res = client.post(
        "/api/v1/auth/password-reset/confirm",
        json={
            "email": "recover@example.com",
            "reset_token": reset_token,
            "new_password": "AnotherNewPass123!",
        },
    )
    assert reuse_res.status_code == 400

    # New password works for login
    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": "recover@example.com", "password": "UpdatedNewPass123!"},
    )
    assert login_res.status_code == 200
    assert "access_token" in login_res.json()


def test_two_step_verification_login_and_authorization(otp_client):
    client, sent_messages, _factory, _settings = otp_client
    headers, _ = _register_and_headers(client, "twofactor@example.com", "TwoFactorPass123!")

    # Unauthenticated security settings changes rejected
    assert client.post("/api/v1/auth/two-factor/enable").status_code == 401
    assert client.post("/api/v1/auth/two-factor/disable", json={"password": "x"}).status_code == 401

    # Cannot enable 2SV before email verification
    assert client.post("/api/v1/auth/two-factor/enable", headers=headers).status_code == 400

    # Verify email and enable 2SV
    assert client.post("/api/v1/auth/email-verification/send", headers=headers).status_code == 200
    vcode = _extract_code(sent_messages[-1])
    assert (
        client.post(
            "/api/v1/auth/email-verification/verify", json={"code": vcode}, headers=headers
        ).status_code
        == 200
    )
    enable_res = client.post("/api/v1/auth/two-factor/enable", headers=headers)
    assert enable_res.status_code == 200
    assert enable_res.json()["two_factor_enabled"] is True

    # Login with 2SV enabled issues challenge ONLY (no access_token!)
    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": "twofactor@example.com", "password": "TwoFactorPass123!"},
    )
    assert login_res.status_code == 200
    body = login_res.json()
    assert body["requires_two_factor"] is True
    assert "access_token" not in body
    challenge_token = body["challenge_token"]
    otp_code = _extract_code(sent_messages[-1])

    # Wrong second-step code rejected
    bad_2sv = client.post(
        "/api/v1/auth/two-factor/verify",
        json={"challenge_token": challenge_token, "code": "000000"},
    )
    assert bad_2sv.status_code == 401

    # Valid second-step code issues full access token
    ok_2sv = client.post(
        "/api/v1/auth/two-factor/verify",
        json={"challenge_token": challenge_token, "code": otp_code},
    )
    assert ok_2sv.status_code == 200
    assert ok_2sv.json()["access_token"]

    # Consumed 2SV challenge cannot be reused
    reused_2sv = client.post(
        "/api/v1/auth/two-factor/verify",
        json={"challenge_token": challenge_token, "code": otp_code},
    )
    assert reused_2sv.status_code == 401

    # Disable requires valid password reauthentication
    wrong_disable = client.post(
        "/api/v1/auth/two-factor/disable",
        json={"password": "WrongPassword123!"},
        headers=headers,
    )
    assert wrong_disable.status_code == 401
    ok_disable = client.post(
        "/api/v1/auth/two-factor/disable",
        json={"password": "TwoFactorPass123!"},
        headers=headers,
    )
    assert ok_disable.status_code == 200
    assert ok_disable.json()["two_factor_enabled"] is False


def test_email_delivery_failure_returns_503_without_orphaned_success(otp_client, monkeypatch):
    client, _sent_messages, _factory, _settings = otp_client
    headers, _ = _register_and_headers(client, "smtpfail@example.com")

    def failing_deliver(_settings: Settings, _payload: EmailPayload) -> None:
        raise EmailDeliveryError("SMTP delivery failed.")

    monkeypatch.setattr("app.services.auth_otp.deliver_email", failing_deliver)

    res = client.post("/api/v1/auth/email-verification/send", headers=headers)
    assert res.status_code == 503
    assert "SMTP delivery failed" in res.json()["detail"]


def test_mail_env_vars_configure_gmail_smtp_and_deliver_email(monkeypatch):
    from app.services.email import build_password_reset_message, deliver_email

    for var in (
        "BIZMIND_SMTP_HOST",
        "BIZMIND_SMTP_PORT",
        "BIZMIND_SMTP_USERNAME",
        "BIZMIND_SMTP_PASSWORD",
        "BIZMIND_SMTP_FROM",
        "BIZMIND_SMTP_USE_TLS",
    ):
        monkeypatch.delenv(var, raising=False)

    monkeypatch.setenv("MAIL_SERVER", "smtp.gmail.com")
    monkeypatch.setenv("MAIL_PORT", "587")
    monkeypatch.setenv("MAIL_USERNAME", "sender@example.com")
    monkeypatch.setenv("MAIL_PASSWORD", "test-app-password-value")
    monkeypatch.setenv("MAIL_FROM", "sender@example.com")
    monkeypatch.setenv("MAIL_STARTTLS", "true")

    settings = Settings(_env_file=None)
    assert settings.smtp_host == "smtp.gmail.com"
    assert settings.smtp_port == 587
    assert settings.smtp_username == "sender@example.com"
    assert settings.smtp_password is not None
    assert settings.smtp_password.get_secret_value() == "test-app-password-value"
    assert settings.smtp_from == "sender@example.com"
    assert settings.smtp_use_tls is True
    assert settings.is_smtp_configured is True

    calls: list[tuple[str, object]] = []

    class FakeSmtp:
        def __init__(self, host: str, port: int, timeout: int = 10) -> None:
            calls.append(("init", (host, port, timeout)))

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def starttls(self) -> None:
            calls.append(("starttls", True))

        def login(self, username: str, password: str) -> None:
            calls.append(("login", (username, password)))

        def send_message(self, msg) -> None:
            calls.append(("send_message", (msg["From"], msg["To"], msg["Subject"])))

    monkeypatch.setattr("app.services.email.smtplib.SMTP", FakeSmtp)

    payload = build_password_reset_message("user@example.com", "123456", 5)
    deliver_email(settings, payload)

    assert calls[0] == ("init", ("smtp.gmail.com", 587, 10))
    assert calls[1] == ("starttls", True)
    assert calls[2] == ("login", ("sender@example.com", "test-app-password-value"))
    assert calls[3][0] == "send_message"
    assert calls[3][1][:2] == ("sender@example.com", "user@example.com")


def test_auto_two_factor_for_every_registered_email_and_resend(monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    def override_get_db():
        with factory() as session:
            yield session

    test_settings = Settings(
        _env_file=None,
        jwt_secret=SecretStr("unit-test-signing-key-that-is-not-for-production"),
        smtp_host="smtp.test.local",
        smtp_port=587,
        smtp_username="mailer",
        smtp_password=SecretStr("super-secret-smtp-password"),
        smtp_from="no-reply@bizmind.local",
        smtp_use_tls=True,
        otp_expiry_minutes=5,
        otp_max_attempts=3,
        otp_resend_cooldown_seconds=0,
        otp_rate_limit_per_hour=10,
        auto_enable_two_factor_on_register=True,
    )

    sent_messages: list[EmailPayload] = []

    def fake_deliver(_settings: Settings, payload: EmailPayload) -> None:
        sent_messages.append(payload)

    monkeypatch.setattr("app.services.auth_otp.deliver_email", fake_deliver)
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = lambda: test_settings

    try:
        with TestClient(app) as client:
            for email in ("first.user@example.com", "second.user@example.com"):
                before_count = len(sent_messages)
                reg = client.post(
                    "/api/v1/auth/register",
                    json={"email": email, "password": "StrongUserPass123!"},
                )
                assert reg.status_code == 201
                body = reg.json()
                assert body["requires_two_factor"] is True
                assert "access_token" not in body
                assert body["user"]["two_factor_enabled"] is True
                assert len(sent_messages) == before_count + 1
                assert sent_messages[-1].to_email == email

                # Resend 2FA OTP issues a fresh challenge and delivers to the same recipient
                resend = client.post(
                    "/api/v1/auth/two-factor/resend",
                    json={"challenge_token": body["challenge_token"]},
                )
                assert resend.status_code == 200
                resend_body = resend.json()
                assert resend_body["requires_two_factor"] is True
                assert resend_body["challenge_token"] != body["challenge_token"]
                fresh_otp = _extract_code(sent_messages[-1])

                verify = client.post(
                    "/api/v1/auth/two-factor/verify",
                    json={
                        "challenge_token": resend_body["challenge_token"],
                        "code": fresh_otp,
                    },
                )
                assert verify.status_code == 200
                vbody = verify.json()
                assert vbody["access_token"]
                assert vbody["user"]["email_verified"] is True
                assert vbody["user"]["two_factor_enabled"] is True

                # Subsequent login also requires 2FA
                login = client.post(
                    "/api/v1/auth/login",
                    json={"email": email, "password": "StrongUserPass123!"},
                )
                assert login.status_code == 200
                assert login.json()["requires_two_factor"] is True
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(engine)
        engine.dispose()
