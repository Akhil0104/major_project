from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt
from pwdlib import PasswordHash
from pwdlib.exceptions import UnknownHashError

from app.core.config import Settings
from app.db.models import User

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
