"""Cryptographic OTP, email verification, password recovery, and two-step verification logic."""

from __future__ import annotations

import hashlib
import hmac
import logging
import re
import secrets
from datetime import UTC, datetime, timedelta
from typing import Literal

from fastapi import BackgroundTasks, HTTPException, status
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.models import AuthOtpChallenge, TwoFactorRecoveryCode, User
from app.db.session import commit_session
from app.services.auth import hash_password, revoke_all_user_refresh_tokens, verify_password
from app.services.email import (
    EmailDeliveryError,
    EmailPayload,
    build_email_verification_message,
    build_password_changed_notification,
    build_password_reset_message,
    build_two_factor_login_message,
    deliver_email,
)

logger = logging.getLogger("bizmind.auth_otp")


def _deliver_email_in_background(settings: Settings, payload: EmailPayload) -> None:
    try:
        deliver_email(settings, payload)
    except EmailDeliveryError:
        logger.warning("Background OTP email delivery failed.")

GENERIC_RECOVERY_MESSAGE = (
    "If an eligible account is associated with that email address, "
    "a verification code has been sent."
)


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def generate_otp_code() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def generate_challenge_token() -> str:
    return secrets.token_urlsafe(32)


def hash_challenge_secret(settings: Settings, raw_value: str) -> str:
    if settings.jwt_secret is None or not settings.jwt_secret.get_secret_value():
        raise RuntimeError("BIZMIND_JWT_SECRET must be configured before hashing OTP challenges.")
    secret_key = settings.jwt_secret.get_secret_value().encode("utf-8")
    return hmac.new(secret_key, raw_value.encode("utf-8"), hashlib.sha256).hexdigest()


def _check_rate_and_cooldown(
    session: Session,
    *,
    email_normalized: str,
    purpose: str,
    settings: Settings,
    now: datetime,
    raise_on_limit: bool,
) -> bool:
    """Return True if sending is permitted; optionally raise 429 when rate-limited."""
    one_hour_ago = now - timedelta(hours=1)
    hourly_count = session.scalar(
        select(func.count(AuthOtpChallenge.id)).where(
            AuthOtpChallenge.email_normalized == email_normalized,
            AuthOtpChallenge.purpose == purpose,
            AuthOtpChallenge.created_at >= one_hour_ago,
        )
    )
    if (hourly_count or 0) >= settings.otp_rate_limit_per_hour:
        if raise_on_limit:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many verification requests. Please try again later.",
            )
        return False

    latest = session.scalar(
        select(AuthOtpChallenge)
        .where(
            AuthOtpChallenge.email_normalized == email_normalized,
            AuthOtpChallenge.purpose == purpose,
            AuthOtpChallenge.consumed_at.is_(None),
        )
        .order_by(AuthOtpChallenge.created_at.desc())
        .limit(1)
    )
    if latest is not None and settings.otp_resend_cooldown_seconds > 0:
        elapsed = (now - _as_utc(latest.last_sent_at)).total_seconds()
        if elapsed < settings.otp_resend_cooldown_seconds:
            if raise_on_limit:
                remaining = int(settings.otp_resend_cooldown_seconds - elapsed) + 1
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=f"Please wait {remaining} seconds before requesting another code.",
                )
            return False
    return True


def _invalidate_previous_challenges(
    session: Session,
    *,
    email_normalized: str,
    purpose: str,
    now: datetime,
) -> None:
    active_rows = session.scalars(
        select(AuthOtpChallenge).where(
            AuthOtpChallenge.email_normalized == email_normalized,
            AuthOtpChallenge.purpose == purpose,
            AuthOtpChallenge.consumed_at.is_(None),
        )
    ).all()
    for row in active_rows:
        row.consumed_at = now


def send_email_verification_otp(
    session: Session,
    settings: Settings,
    user: User,
) -> tuple[str, int]:
    if user.email_verified:
        return "Email is already verified.", 0

    now = datetime.now(UTC)
    email_norm = user.email.strip().lower()
    _check_rate_and_cooldown(
        session,
        email_normalized=email_norm,
        purpose="email_verification",
        settings=settings,
        now=now,
        raise_on_limit=True,
    )

    code = generate_otp_code()
    _invalidate_previous_challenges(
        session, email_normalized=email_norm, purpose="email_verification", now=now
    )
    challenge = AuthOtpChallenge(
        user_id=user.id,
        email_normalized=email_norm,
        purpose="email_verification",
        otp_hash=hash_challenge_secret(settings, code),
        expires_at=now + timedelta(minutes=settings.otp_expiry_minutes),
        attempts=0,
        max_attempts=settings.otp_max_attempts,
        last_sent_at=now,
        created_at=now,
    )
    session.add(challenge)

    try:
        deliver_email(
            settings,
            build_email_verification_message(user.email, code, settings.otp_expiry_minutes),
        )
    except EmailDeliveryError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from None

    commit_session(session)
    return "Verification code sent to your email address.", settings.otp_resend_cooldown_seconds


def verify_email_otp(
    session: Session,
    settings: Settings,
    user: User,
    code: str,
) -> User:
    if user.email_verified:
        return user

    now = datetime.now(UTC)
    email_norm = user.email.strip().lower()
    challenge = session.scalar(
        select(AuthOtpChallenge)
        .where(
            AuthOtpChallenge.user_id == user.id,
            AuthOtpChallenge.email_normalized == email_norm,
            AuthOtpChallenge.purpose == "email_verification",
            AuthOtpChallenge.consumed_at.is_(None),
        )
        .order_by(AuthOtpChallenge.created_at.desc())
        .limit(1)
    )
    if challenge is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No active verification code found. Request a new code.",
        )
    if _as_utc(challenge.expires_at) <= now:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The verification code has expired. Request a new code.",
        )
    if challenge.attempts >= challenge.max_attempts:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed attempts. Request a new verification code.",
        )

    expected_hash = hash_challenge_secret(settings, code.strip())
    if not hmac.compare_digest(challenge.otp_hash, expected_hash):
        challenge.attempts += 1
        commit_session(session)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The verification code is invalid.",
        )

    challenge.verified_at = now
    challenge.consumed_at = now
    user.email_verified = True
    user.email_verified_at = now
    user.updated_at = now
    commit_session(session)
    session.refresh(user)
    return user


def start_password_reset(
    session: Session,
    settings: Settings,
    raw_email: str,
    background_tasks: BackgroundTasks | None = None,
) -> str:
    if not settings.is_smtp_configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Email delivery is currently unavailable.",
        )

    now = datetime.now(UTC)
    email_norm = raw_email.strip().lower()
    user = session.scalar(select(User).where(User.email == email_norm))

    # Only verified accounts are eligible for password recovery OTPs (prevents enumeration & abuse)
    if user is None or not user.email_verified:
        return GENERIC_RECOVERY_MESSAGE

    permitted = _check_rate_and_cooldown(
        session,
        email_normalized=email_norm,
        purpose="password_reset",
        settings=settings,
        now=now,
        raise_on_limit=False,
    )
    if not permitted:
        return GENERIC_RECOVERY_MESSAGE

    code = generate_otp_code()
    _invalidate_previous_challenges(
        session, email_normalized=email_norm, purpose="password_reset", now=now
    )
    challenge = AuthOtpChallenge(
        user_id=user.id,
        email_normalized=email_norm,
        purpose="password_reset",
        otp_hash=hash_challenge_secret(settings, code),
        expires_at=now + timedelta(minutes=settings.otp_expiry_minutes),
        attempts=0,
        max_attempts=settings.otp_max_attempts,
        last_sent_at=now,
        created_at=now,
    )
    session.add(challenge)

    payload = build_password_reset_message(user.email, code, settings.otp_expiry_minutes)
    if background_tasks is not None:
        commit_session(session)
        background_tasks.add_task(_deliver_email_in_background, settings, payload)
        return GENERIC_RECOVERY_MESSAGE

    try:
        deliver_email(settings, payload)
    except EmailDeliveryError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from None

    commit_session(session)
    return GENERIC_RECOVERY_MESSAGE


def verify_password_reset_otp(
    session: Session,
    settings: Settings,
    raw_email: str,
    code: str,
) -> str:
    now = datetime.now(UTC)
    email_norm = raw_email.strip().lower()
    challenge = session.scalar(
        select(AuthOtpChallenge)
        .where(
            AuthOtpChallenge.email_normalized == email_norm,
            AuthOtpChallenge.purpose == "password_reset",
            AuthOtpChallenge.consumed_at.is_(None),
            AuthOtpChallenge.verified_at.is_(None),
        )
        .order_by(AuthOtpChallenge.created_at.desc())
        .limit(1)
    )
    if (
        challenge is None
        or _as_utc(challenge.expires_at) <= now
        or challenge.attempts >= challenge.max_attempts
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The verification code is invalid or expired.",
        )

    expected_hash = hash_challenge_secret(settings, code.strip())
    if not hmac.compare_digest(challenge.otp_hash, expected_hash):
        challenge.attempts += 1
        commit_session(session)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The verification code is invalid or expired.",
        )

    reset_token = generate_challenge_token()
    challenge.verified_at = now
    challenge.challenge_token_hash = hash_challenge_secret(settings, reset_token)
    commit_session(session)
    return reset_token


def complete_password_reset(
    session: Session,
    settings: Settings,
    raw_email: str,
    reset_token: str,
    new_password: str,
) -> None:
    now = datetime.now(UTC)
    email_norm = raw_email.strip().lower()
    token_hash = hash_challenge_secret(settings, reset_token.strip())

    challenge = session.scalar(
        select(AuthOtpChallenge)
        .where(
            AuthOtpChallenge.email_normalized == email_norm,
            AuthOtpChallenge.purpose == "password_reset",
            AuthOtpChallenge.challenge_token_hash == token_hash,
            AuthOtpChallenge.verified_at.is_not(None),
            AuthOtpChallenge.consumed_at.is_(None),
        )
        .order_by(AuthOtpChallenge.created_at.desc())
        .limit(1)
    )
    if challenge is None or _as_utc(challenge.expires_at) <= now or challenge.user_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The password reset session is invalid or expired.",
        )

    user = session.scalar(select(User).where(User.id == challenge.user_id))
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The password reset session is invalid or expired.",
        )

    user.password_hash = hash_password(new_password)
    user.token_version += 1
    user.updated_at = now
    challenge.consumed_at = now
    commit_session(session)
    revoke_all_user_refresh_tokens(session, user.id)

    try:
        if settings.is_smtp_configured:
            deliver_email(settings, build_password_changed_notification(user.email))
    except EmailDeliveryError:
        pass


def start_two_factor_login_challenge(
    session: Session,
    settings: Settings,
    user: User,
    background_tasks: BackgroundTasks | None = None,
) -> tuple[str, int, Literal["email", "recovery_code_only"]]:
    now = datetime.now(UTC)
    email_norm = user.email.strip().lower()
    code = generate_otp_code()
    challenge_token = generate_challenge_token()

    _invalidate_previous_challenges(
        session, email_normalized=email_norm, purpose="two_factor_login", now=now
    )
    expires_in = settings.otp_expiry_minutes * 60
    challenge = AuthOtpChallenge(
        user_id=user.id,
        email_normalized=email_norm,
        purpose="two_factor_login",
        challenge_token_hash=hash_challenge_secret(settings, challenge_token),
        otp_hash=hash_challenge_secret(settings, code),
        expires_at=now + timedelta(seconds=expires_in),
        attempts=0,
        max_attempts=settings.otp_max_attempts,
        last_sent_at=now,
        created_at=now,
    )
    session.add(challenge)

    payload = build_two_factor_login_message(user.email, code, settings.otp_expiry_minutes)
    delivery_channel: Literal["email", "recovery_code_only"] = "email"

    if background_tasks is not None and settings.is_smtp_configured:
        commit_session(session)
        background_tasks.add_task(_deliver_email_in_background, settings, payload)
        return challenge_token, expires_in, delivery_channel

    try:
        deliver_email(settings, payload)
    except EmailDeliveryError as exc:
        has_recovery_code = (
            session.scalar(
                select(TwoFactorRecoveryCode.id)
                .where(
                    TwoFactorRecoveryCode.user_id == user.id,
                    TwoFactorRecoveryCode.used_at.is_(None),
                )
                .limit(1)
            )
            is not None
        )
        if not has_recovery_code:
            session.rollback()
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=(
                    f"{exc} Configure SMTP credentials (MAIL_SERVER/MAIL_USERNAME/MAIL_PASSWORD) "
                    "in backend/.env or use a saved backup recovery code."
                ),
            ) from None
        delivery_channel = "recovery_code_only"

    commit_session(session)
    return challenge_token, expires_in, delivery_channel


def verify_two_factor_login_challenge(
    session: Session,
    settings: Settings,
    challenge_token: str,
    code: str,
) -> User:
    now = datetime.now(UTC)
    token_hash = hash_challenge_secret(settings, challenge_token.strip())
    challenge = session.scalar(
        select(AuthOtpChallenge)
        .where(
            AuthOtpChallenge.purpose == "two_factor_login",
            AuthOtpChallenge.challenge_token_hash == token_hash,
            AuthOtpChallenge.consumed_at.is_(None),
        )
        .order_by(AuthOtpChallenge.created_at.desc())
        .limit(1)
    )
    if challenge is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Two-step verification challenge is invalid.",
        )
    if _as_utc(challenge.expires_at) <= now:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Two-step verification code has expired. Sign in again.",
        )
    if challenge.attempts >= challenge.max_attempts:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many verification attempts. Sign in again.",
        )

    stripped = code.strip()
    matched = False
    matched_via_email_otp = False
    if len(stripped) == 6 and stripped.isdigit():
        expected_hash = hash_challenge_secret(settings, stripped)
        matched = hmac.compare_digest(challenge.otp_hash, expected_hash)
        matched_via_email_otp = matched

    if not matched and challenge.user_id is not None:
        normalized_recovery = re.sub(r"[^A-Z0-9]", "", stripped.upper())
        if len(normalized_recovery) == 8:
            rec_hash = hash_challenge_secret(settings, normalized_recovery)
            recovery_record = session.scalar(
                select(TwoFactorRecoveryCode)
                .where(
                    TwoFactorRecoveryCode.user_id == challenge.user_id,
                    TwoFactorRecoveryCode.code_hash == rec_hash,
                    TwoFactorRecoveryCode.used_at.is_(None),
                )
                .limit(1)
            )
            if recovery_record is not None:
                recovery_record.used_at = now
                matched = True

    if not matched:
        challenge.attempts += 1
        commit_session(session)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid two-step verification code.",
        )

    user = session.scalar(select(User).where(User.id == challenge.user_id))
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Two-step verification challenge is invalid.",
        )

    challenge.verified_at = now
    challenge.consumed_at = now
    if matched_via_email_otp and not user.email_verified:
        user.email_verified = True
        user.email_verified_at = now
        user.updated_at = now
    commit_session(session)
    if user.two_factor_enabled:
        has_recovery_code = (
            session.scalar(
                select(TwoFactorRecoveryCode.id)
                .where(
                    TwoFactorRecoveryCode.user_id == user.id,
                    TwoFactorRecoveryCode.used_at.is_(None),
                )
                .limit(1)
            )
            is not None
        )
        if not has_recovery_code:
            generate_two_factor_recovery_codes(session, settings, user)
    session.refresh(user)
    return user


def resend_two_factor_login_challenge(
    session: Session,
    settings: Settings,
    challenge_token: str,
    background_tasks: BackgroundTasks | None = None,
) -> tuple[User, str, int, Literal["email", "recovery_code_only"]]:
    now = datetime.now(UTC)
    token_hash = hash_challenge_secret(settings, challenge_token.strip())
    challenge = session.scalar(
        select(AuthOtpChallenge)
        .where(
            AuthOtpChallenge.purpose == "two_factor_login",
            AuthOtpChallenge.challenge_token_hash == token_hash,
            AuthOtpChallenge.consumed_at.is_(None),
        )
        .order_by(AuthOtpChallenge.created_at.desc())
        .limit(1)
    )
    if challenge is None or _as_utc(challenge.expires_at) <= now or challenge.user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Two-step verification session expired. Please sign in again.",
        )

    user = session.scalar(select(User).where(User.id == challenge.user_id))
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Two-step verification session expired. Please sign in again.",
        )

    _check_rate_and_cooldown(
        session,
        email_normalized=user.email.strip().lower(),
        purpose="two_factor_login",
        settings=settings,
        now=now,
        raise_on_limit=True,
    )
    new_token, expires_in, channel = start_two_factor_login_challenge(
        session, settings, user, background_tasks=background_tasks
    )
    return user, new_token, expires_in, channel


RECOVERY_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def generate_two_factor_recovery_codes(
    session: Session,
    settings: Settings,
    user: User,
    *,
    count: int = 8,
) -> list[str]:
    if not user.two_factor_enabled:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Enable two-step verification before generating recovery codes.",
        )
    now = datetime.now(UTC)
    session.execute(
        delete(TwoFactorRecoveryCode).where(TwoFactorRecoveryCode.user_id == user.id)
    )
    plaintext_codes: list[str] = []
    for _ in range(count):
        raw = "".join(secrets.choice(RECOVERY_CODE_ALPHABET) for _ in range(8))
        plaintext_codes.append(f"{raw[:4]}-{raw[4:]}")
        session.add(
            TwoFactorRecoveryCode(
                user_id=user.id,
                code_hash=hash_challenge_secret(settings, raw),
                created_at=now,
            )
        )
    commit_session(session)
    return plaintext_codes


def enable_two_factor(session: Session, user: User) -> User:
    if not user.email_verified:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Verify your email address before enabling two-step verification.",
        )
    user.two_factor_enabled = True
    user.updated_at = datetime.now(UTC)
    commit_session(session)
    session.refresh(user)
    return user


def disable_two_factor(session: Session, user: User, password: str) -> User:
    if not verify_password(password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Password is incorrect.",
        )
    user.two_factor_enabled = False
    user.updated_at = datetime.now(UTC)
    session.execute(
        delete(TwoFactorRecoveryCode).where(TwoFactorRecoveryCode.user_id == user.id)
    )
    commit_session(session)
    session.refresh(user)
    return user
