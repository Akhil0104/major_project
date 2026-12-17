import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.api.dependencies import CurrentUser, DatabaseSession
from app.core.config import Settings, get_settings
from app.db.models import User
from app.db.session import commit_session
from app.schemas.auth import (
    Credentials,
    MessageResponse,
    OtpCodeVerifyRequest,
    OtpSendResponse,
    PasswordResetConfirmRequest,
    PasswordResetRequest,
    PasswordResetVerifyRequest,
    PasswordResetVerifyResponse,
    ProfileUpdateRequest,
    TokenResponse,
    TwoFactorChallengeResponse,
    TwoFactorDisableRequest,
    TwoFactorVerifyRequest,
    UserResponse,
)
from app.services.auth import create_access_token, hash_password, verify_password
from app.services.auth_otp import (
    complete_password_reset,
    disable_two_factor,
    enable_two_factor,
    send_email_verification_otp,
    start_password_reset,
    start_two_factor_login_challenge,
    verify_email_otp,
    verify_password_reset_otp,
    verify_two_factor_login_challenge,
)

router = APIRouter(prefix="/auth", tags=["auth"])
logger = logging.getLogger("bizmind.auth")


def serialize_user(user: User) -> UserResponse:
    return UserResponse(
        id=str(user.id),
        email=user.email,
        full_name=user.full_name,
        phone=user.phone,
        email_verified=bool(user.email_verified),
        two_factor_enabled=bool(user.two_factor_enabled),
    )


def build_token_response(user: User, settings: Settings) -> TokenResponse:
    token, expires_in = create_access_token(user, settings)
    return TokenResponse(
        access_token=token,
        expires_in=expires_in,
        user=serialize_user(user),
    )


def ensure_auth_configured(settings: Settings) -> None:
    if settings.jwt_secret is None or not settings.jwt_secret.get_secret_value():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication is not configured.",
        )


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(
    credentials: Credentials,
    session: DatabaseSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> TokenResponse:
    ensure_auth_configured(settings)
    email = str(credentials.email).strip().lower()
    try:
        existing_user = session.scalar(select(User).where(User.email == email))
        if existing_user is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account already exists.",
            )

        user = User(email=email, password_hash=hash_password(credentials.password))
        session.add(user)
        try:
            commit_session(session)
        except IntegrityError:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT, detail="An account already exists."
            ) from None
        session.refresh(user)
    except HTTPException:
        raise
    except SQLAlchemyError:
        session.rollback()
        logger.exception("Database error during user registration")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service is temporarily unavailable.",
        ) from None
    return build_token_response(user, settings)


@router.post("/login", response_model=TokenResponse | TwoFactorChallengeResponse)
def login(
    credentials: Credentials,
    session: DatabaseSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> TokenResponse | TwoFactorChallengeResponse:
    ensure_auth_configured(settings)
    email = str(credentials.email).strip().lower()
    try:
        user = session.scalar(select(User).where(User.email == email))
    except SQLAlchemyError:
        logger.exception("Database error during user login")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service is temporarily unavailable.",
        ) from None
    if user is None or not verify_password(credentials.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email or password is incorrect.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if user.two_factor_enabled:
        challenge_token, expires_in = start_two_factor_login_challenge(session, settings, user)
        return TwoFactorChallengeResponse(
            challenge_token=challenge_token,
            expires_in=expires_in,
            user=serialize_user(user),
        )
    return build_token_response(user, settings)


@router.get("/me", response_model=UserResponse)
def get_me(current_user: CurrentUser) -> UserResponse:
    return serialize_user(current_user)


@router.patch("/me", response_model=UserResponse)
def update_me(
    payload: ProfileUpdateRequest,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> UserResponse:
    fields_set = payload.model_fields_set
    if "full_name" in fields_set:
        current_user.full_name = payload.full_name
    if "phone" in fields_set:
        current_user.phone = payload.phone
    commit_session(session)
    session.refresh(current_user)
    return serialize_user(current_user)


@router.post("/email-verification/send", response_model=OtpSendResponse)
def send_verification(
    current_user: CurrentUser,
    session: DatabaseSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> OtpSendResponse:
    ensure_auth_configured(settings)
    detail, cooldown = send_email_verification_otp(session, settings, current_user)
    return OtpSendResponse(detail=detail, cooldown_seconds=cooldown)


@router.post("/email-verification/verify", response_model=UserResponse)
def verify_verification(
    payload: OtpCodeVerifyRequest,
    current_user: CurrentUser,
    session: DatabaseSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> UserResponse:
    ensure_auth_configured(settings)
    user = verify_email_otp(session, settings, current_user, payload.code)
    return serialize_user(user)


@router.post("/password-reset/request", response_model=MessageResponse)
def request_password_reset(
    payload: PasswordResetRequest,
    session: DatabaseSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> MessageResponse:
    ensure_auth_configured(settings)
    detail = start_password_reset(session, settings, str(payload.email))
    return MessageResponse(detail=detail)


@router.post("/password-reset/verify", response_model=PasswordResetVerifyResponse)
def verify_reset_otp(
    payload: PasswordResetVerifyRequest,
    session: DatabaseSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> PasswordResetVerifyResponse:
    ensure_auth_configured(settings)
    reset_token = verify_password_reset_otp(session, settings, str(payload.email), payload.code)
    return PasswordResetVerifyResponse(reset_token=reset_token)


@router.post("/password-reset/confirm", response_model=MessageResponse)
def confirm_password_reset(
    payload: PasswordResetConfirmRequest,
    session: DatabaseSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> MessageResponse:
    ensure_auth_configured(settings)
    complete_password_reset(
        session,
        settings,
        str(payload.email),
        payload.reset_token,
        payload.new_password,
    )
    return MessageResponse(detail="Password has been reset. Please sign in with your new password.")


@router.post("/two-factor/verify", response_model=TokenResponse)
def verify_two_factor_login(
    payload: TwoFactorVerifyRequest,
    session: DatabaseSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> TokenResponse:
    ensure_auth_configured(settings)
    user = verify_two_factor_login_challenge(
        session, settings, payload.challenge_token, payload.code
    )
    return build_token_response(user, settings)


@router.post("/two-factor/enable", response_model=UserResponse)
def enable_two_factor_auth(
    current_user: CurrentUser,
    session: DatabaseSession,
) -> UserResponse:
    user = enable_two_factor(session, current_user)
    return serialize_user(user)


@router.post("/two-factor/disable", response_model=UserResponse)
def disable_two_factor_auth(
    payload: TwoFactorDisableRequest,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> UserResponse:
    user = disable_two_factor(session, current_user, payload.password)
    return serialize_user(user)
