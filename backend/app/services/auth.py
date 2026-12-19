import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt
from fastapi import HTTPException, status
from pwdlib import PasswordHash
from pwdlib.exceptions import UnknownHashError
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.models import AuthRefreshToken, User
from app.db.session import commit_session

password_hash = PasswordHash.recommended()


def hash_password(password: str) -> str:
    return password_hash.hash(password)


def verify_password(password: str, stored_hash: str) -> bool:
    if not stored_hash:
        return False
    try:
        return password_hash.verify(password, stored_hash)
    except (UnknownHashError, ValueError, TypeError):
        return False


def create_access_token(user: User, settings: Settings) -> tuple[str, int]:
    if settings.jwt_secret is None or not settings.jwt_secret.get_secret_value():
        raise RuntimeError("BIZMIND_JWT_SECRET must be configured before issuing access tokens.")

    expires_in = settings.access_token_minutes * 60
    expires_at = datetime.now(UTC) + timedelta(seconds=expires_in)
    token = jwt.encode(
        {
            "sub": str(user.id),
            "tv": getattr(user, "token_version", 1) or 1,
            "exp": expires_at,
        },
        settings.jwt_secret.get_secret_value(),
        algorithm="HS256",
    )
    return token, expires_in


def decode_access_token_claims(token: str, settings: Settings) -> tuple[UUID, int]:
    if settings.jwt_secret is None or not settings.jwt_secret.get_secret_value():
        raise RuntimeError("BIZMIND_JWT_SECRET must be configured before validating tokens.")

    payload = jwt.decode(token, settings.jwt_secret.get_secret_value(), algorithms=["HS256"])
    subject = payload.get("sub")
    if not isinstance(subject, str):
        raise jwt.InvalidTokenError("Token subject is invalid.")
    raw_tv = payload.get("tv", 1)
    if not isinstance(raw_tv, int) or raw_tv < 1:
        raise jwt.InvalidTokenError("Token version is invalid.")
    return UUID(subject), raw_tv


def decode_access_token(token: str, settings: Settings) -> UUID:
    user_id, _ = decode_access_token_claims(token, settings)
    return user_id


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _refresh_hash_key(settings: Settings) -> bytes:
    secret = settings.jwt_secret.get_secret_value() if settings.jwt_secret else ""
    if not secret:
        raise RuntimeError("BIZMIND_JWT_SECRET must be configured before issuing refresh tokens.")
    return secret.encode("utf-8")


def hash_refresh_token(settings: Settings, raw_token: str) -> str:
    return hmac.new(
        _refresh_hash_key(settings),
        raw_token.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def create_refresh_token_record(
    session: Session,
    settings: Settings,
    user: User,
    *,
    user_agent: str | None = None,
) -> str:
    now = datetime.now(UTC)
    raw_token = secrets.token_urlsafe(48)
    record = AuthRefreshToken(
        user_id=user.id,
        token_hash=hash_refresh_token(settings, raw_token),
        expires_at=now + timedelta(days=settings.refresh_token_days),
        user_agent=(user_agent or "")[:255] or None,
        created_at=now,
    )
    session.add(record)
    commit_session(session)
    return raw_token


def revoke_all_user_refresh_tokens(session: Session, user_id: UUID) -> None:
    now = datetime.now(UTC)
    session.execute(
        update(AuthRefreshToken)
        .where(
            AuthRefreshToken.user_id == user_id,
            AuthRefreshToken.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    commit_session(session)


def revoke_refresh_token(session: Session, settings: Settings, raw_token: str | None) -> None:
    if not raw_token:
        return
    token_hash = hash_refresh_token(settings, raw_token)
    record = session.scalar(
        select(AuthRefreshToken).where(AuthRefreshToken.token_hash == token_hash)
    )
    if record is not None and record.revoked_at is None:
        record.revoked_at = datetime.now(UTC)
        commit_session(session)


def rotate_refresh_token(
    session: Session,
    settings: Settings,
    raw_token: str | None,
    *,
    user_agent: str | None = None,
) -> tuple[User, str]:
    if not raw_token or not raw_token.strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh session is missing or expired. Please sign in again.",
        )

    now = datetime.now(UTC)
    token_hash = hash_refresh_token(settings, raw_token.strip())
    record = session.scalar(
        select(AuthRefreshToken)
        .where(AuthRefreshToken.token_hash == token_hash)
        .with_for_update()
    )
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh session is invalid or expired. Please sign in again.",
        )

    if record.revoked_at is not None:
        # Refresh token reuse detected: revoke all active sessions for safety.
        revoke_all_user_refresh_tokens(session, record.user_id)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh session is no longer valid. Please sign in again.",
        )

    if _as_utc(record.expires_at) <= now:
        record.revoked_at = now
        commit_session(session)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh session has expired. Please sign in again.",
        )

    user = session.scalar(select(User).where(User.id == record.user_id))
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh session is invalid.",
        )

    new_raw_token = secrets.token_urlsafe(48)
    new_record = AuthRefreshToken(
        user_id=user.id,
        token_hash=hash_refresh_token(settings, new_raw_token),
        expires_at=now + timedelta(days=settings.refresh_token_days),
        user_agent=(user_agent or "")[:255] or None,
        created_at=now,
    )
    session.add(new_record)
    session.flush()
    record.revoked_at = now
    record.replaced_by_id = new_record.id
    commit_session(session)
    return user, new_raw_token
