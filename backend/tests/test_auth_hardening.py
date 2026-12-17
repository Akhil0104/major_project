from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import OperationalError

from app.db.models import User
from app.db.session import get_db
from app.main import app


def test_login_valid_invalid_and_missing_fields(client: TestClient) -> None:
    password = "a-very-secure-password-123"
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": "login-check@example.com", "password": password},
    )
    assert reg.status_code == 201

    session_gen = app.dependency_overrides[get_db]()
    session = next(session_gen)
    try:
        user = session.scalar(select(User).where(User.email == "login-check@example.com"))
        assert user is not None
        assert user.password_hash != password
        assert user.password_hash.startswith("$")
    finally:
        session_gen.close()

    ok_login = client.post(
        "/api/v1/auth/login",
        json={"email": "login-check@example.com", "password": password},
    )
    assert ok_login.status_code == 200
    body = ok_login.json()
    assert body["token_type"] == "bearer"
    assert isinstance(body["access_token"], str) and len(body["access_token"]) > 20

    bad_login = client.post(
        "/api/v1/auth/login",
        json={"email": "login-check@example.com", "password": "wrong-password-123"},
    )
    assert bad_login.status_code == 401
    assert bad_login.json() == {"detail": "Email or password is incorrect."}

    missing_fields = client.post("/api/v1/auth/login", json={})
    assert missing_fields.status_code == 422


def test_login_corrupted_password_hash_returns_401(client: TestClient) -> None:
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": "corrupt-hash@example.com", "password": "a-very-secure-password-123"},
    )
    assert reg.status_code == 201

    session_gen = app.dependency_overrides[get_db]()
    session = next(session_gen)
    try:
        user = session.scalar(select(User).where(User.email == "corrupt-hash@example.com"))
        assert user is not None
        user.password_hash = "not-a-valid-argon2-hash"
        session.commit()
    finally:
        session_gen.close()

    resp = client.post(
        "/api/v1/auth/login",
        json={"email": "corrupt-hash@example.com", "password": "a-very-secure-password-123"},
    )
    assert resp.status_code == 401
    assert resp.json() == {"detail": "Email or password is incorrect."}


def test_login_database_error_returns_safe_503(client: TestClient) -> None:
    class BrokenSession:
        def scalar(self, *_args: object, **_kwargs: object) -> object:
            raise OperationalError(
                "SELECT 1",
                {},
                Exception("postgresql://secret_user:secret_pass@db.internal:5432/bizmind"),
            )

    original_override = app.dependency_overrides.get(get_db)

    def _broken_db():
        yield BrokenSession()

    app.dependency_overrides[get_db] = _broken_db
    try:
        resp = client.post(
            "/api/v1/auth/login",
            json={"email": "any@example.com", "password": "a-very-secure-password-123"},
        )
        assert resp.status_code == 503
        assert resp.json() == {"detail": "Authentication service is temporarily unavailable."}
        assert "secret_pass" not in resp.text
        assert "postgresql://" not in resp.text
    finally:
        if original_override is not None:
            app.dependency_overrides[get_db] = original_override
        else:
            app.dependency_overrides.pop(get_db, None)
