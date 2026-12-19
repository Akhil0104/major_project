import logging
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response, status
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
    RecoveryCodesResponse,
    TokenResponse,
    TwoFactorChallengeResponse,
    TwoFactorDisableRequest,
    TwoFactorEnableResponse,
    TwoFactorResendRequest,
    TwoFactorVerifyRequest,
    UserResponse,
)
from app.services.auth import (
    create_access_token,
    create_refresh_token_record,
    hash_password,
    revoke_refresh_token,
    rotate_refresh_token,
    verify_password,
)
from app.services.auth_otp import (
    complete_password_reset,
    disable_two_factor,
    enable_two_factor,
    generate_two_factor_recovery_codes,
    resend_two_factor_login_challenge,
    send_email_verification_otp,
    start_password_reset,
    start_two_factor_login_challenge,
    verify_email_otp,
    verify_password_reset_otp,
    verify_two_factor_login_challenge,
)

router = APIRouter(prefix="/auth", tags=["auth"])
logger = logging.getLogger("bizmind.auth")
REFRESH_COOKIE_NAME = "bizmind_refresh_token"


def _set_refresh_cookie(response: Response, settings: Settings, raw_token: str) -> None:
    is_prod = settings.environment == "production"
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=raw_token,
        max_age=settings.refresh_token_days * 86400,
        httponly=True,
        secure=is_prod,
        samesite="none" if is_prod else "lax",
        path=f"{settings.api_prefix}/auth",
    )


def _clear_refresh_cookie(response: Response, settings: Settings) -> None:
    is_prod = settings.environment == "production"
    response.delete_cookie(
        key=REFRESH_COOKIE_NAME,
        httponly=True,
        secure=is_prod,
        samesite="none" if is_prod else "lax",
        path=f"{settings.api_prefix}/auth",
    )


def serialize_user(user: User, settings: Settings | None = None) -> UserResponse:
    return UserResponse(
        id=str(user.id),
        email=user.email,
        full_name=user.full_name,
        phone=user.phone,
        email_verified=bool(user.email_verified),
        two_factor_enabled=bool(user.two_factor_enabled),
        smtp_configured=bool(settings and settings.is_smtp_configured),
    )


def build_token_response(user: User, settings: Settings) -> TokenResponse:
    token, expires_in = create_access_token(user, settings)
    return TokenResponse(
        access_token=token,
        expires_in=expires_in,
        user=serialize_user(user, settings),
    )


def ensure_auth_configured(settings: Settings) -> None:
    if settings.jwt_secret is None or not settings.jwt_secret.get_secret_value():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication is not configured.",
        )


def _is_deliverable_email(email: str) -> bool:
    return not email.strip().lower().endswith((".local", ".localhost", ".invalid"))


@router.post(
    "/register",
    response_model=TokenResponse | TwoFactorChallengeResponse,
    status_code=status.HTTP_201_CREATED,
)
def register(
    credentials: Credentials,
    request: Request,
    response: Response,
    background_tasks: BackgroundTasks,
    session: DatabaseSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> TokenResponse | TwoFactorChallengeResponse:
    ensure_auth_configured(settings)
    email = str(credentials.email).strip().lower()
    enable_auto_2fa = (
        settings.auto_enable_two_factor_on_register
        and settings.is_smtp_configured
        and _is_deliverable_email(email)
    )
    try:
        existing_user = session.scalar(select(User).where(User.email == email))
        if existing_user is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account already exists.",
            )

        user = User(
            email=email,
            password_hash=hash_password(credentials.password),
            two_factor_enabled=enable_auto_2fa,
        )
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
    if enable_auto_2fa:
        try:
            challenge_token, expires_in, delivery_channel = start_two_factor_login_challenge(
                session, settings, user, background_tasks=background_tasks
            )
        except HTTPException:
            # Clean up the unverified account if the initial verification OTP could not be delivered
            session.delete(user)
            commit_session(session)
            raise
        return TwoFactorChallengeResponse(
            challenge_token=challenge_token,
            expires_in=expires_in,
            delivery_channel=delivery_channel,
            user=serialize_user(user, settings),
        )
    raw_refresh = create_refresh_token_record(
        session,
        settings,
        user,
        user_agent=request.headers.get("user-agent"),
    )
    _set_refresh_cookie(response, settings, raw_refresh)
    return build_token_response(user, settings)


@router.post("/login", response_model=TokenResponse | TwoFactorChallengeResponse)
def login(
    credentials: Credentials,
    request: Request,
    response: Response,
    background_tasks: BackgroundTasks,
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
    if (
        not user.two_factor_enabled
        and not user.email_verified
        and settings.auto_enable_two_factor_on_register
        and settings.is_smtp_configured
        and _is_deliverable_email(email)
    ):
        user.two_factor_enabled = True
        commit_session(session)
        session.refresh(user)
    if user.two_factor_enabled:
        challenge_token, expires_in, delivery_channel = start_two_factor_login_challenge(
            session, settings, user, background_tasks=background_tasks
        )
        return TwoFactorChallengeResponse(
            challenge_token=challenge_token,
            expires_in=expires_in,
            delivery_channel=delivery_channel,
            user=serialize_user(user, settings),
        )
    raw_refresh = create_refresh_token_record(
        session,
        settings,
        user,
        user_agent=request.headers.get("user-agent"),
    )
    _set_refresh_cookie(response, settings, raw_refresh)
    return build_token_response(user, settings)


@router.post("/refresh", response_model=TokenResponse)
def refresh_session(
    request: Request,
    response: Response,
    session: DatabaseSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> TokenResponse:
    ensure_auth_configured(settings)
    raw_cookie = request.cookies.get(REFRESH_COOKIE_NAME)
    try:
        user, new_refresh = rotate_refresh_token(
            session,
            settings,
            raw_cookie,
            user_agent=request.headers.get("user-agent"),
        )
    except HTTPException:
        _clear_refresh_cookie(response, settings)
        raise
    _set_refresh_cookie(response, settings, new_refresh)
    return build_token_response(user, settings)


@router.post("/logout", response_model=MessageResponse)
def logout_session(
    request: Request,
    response: Response,
    session: DatabaseSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> MessageResponse:
    raw_cookie = request.cookies.get(REFRESH_COOKIE_NAME)
    if raw_cookie and settings.jwt_secret is not None:
        revoke_refresh_token(session, settings, raw_cookie)
    _clear_refresh_cookie(response, settings)
    return MessageResponse(detail="Signed out.")


@router.get("/me", response_model=UserResponse)
def get_me(
    current_user: CurrentUser,
    settings: Annotated[Settings, Depends(get_settings)],
) -> UserResponse:
    return serialize_user(current_user, settings)


@router.patch("/me", response_model=UserResponse)
def update_me(
    payload: ProfileUpdateRequest,
    current_user: CurrentUser,
    session: DatabaseSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> UserResponse:
    fields_set = payload.model_fields_set
    if "full_name" in fields_set:
        current_user.full_name = payload.full_name
    if "phone" in fields_set:
        current_user.phone = payload.phone
    commit_session(session)
    session.refresh(current_user)
    return serialize_user(current_user, settings)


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
    return serialize_user(user, settings)


@router.post("/password-reset/request", response_model=MessageResponse)
def request_password_reset(
    payload: PasswordResetRequest,
    background_tasks: BackgroundTasks,
    session: DatabaseSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> MessageResponse:
    ensure_auth_configured(settings)
    detail = start_password_reset(
        session, settings, str(payload.email), background_tasks=background_tasks
    )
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
    request: Request,
    response: Response,
    session: DatabaseSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> TokenResponse:
    ensure_auth_configured(settings)
    user = verify_two_factor_login_challenge(
        session, settings, payload.challenge_token, payload.code
    )
    raw_refresh = create_refresh_token_record(
        session,
        settings,
        user,
        user_agent=request.headers.get("user-agent"),
    )
    _set_refresh_cookie(response, settings, raw_refresh)
    return build_token_response(user, settings)


@router.post("/two-factor/resend", response_model=TwoFactorChallengeResponse)
def resend_two_factor_login(
    payload: TwoFactorResendRequest,
    background_tasks: BackgroundTasks,
    session: DatabaseSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> TwoFactorChallengeResponse:
    ensure_auth_configured(settings)
    user, challenge_token, expires_in, delivery_channel = resend_two_factor_login_challenge(
        session, settings, payload.challenge_token, background_tasks=background_tasks
    )
    return TwoFactorChallengeResponse(
        challenge_token=challenge_token,
        expires_in=expires_in,
        delivery_channel=delivery_channel,
        user=serialize_user(user, settings),
    )


@router.post("/two-factor/enable", response_model=TwoFactorEnableResponse)
def enable_two_factor_auth(
    current_user: CurrentUser,
    session: DatabaseSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> TwoFactorEnableResponse:
    ensure_auth_configured(settings)
    if not settings.is_smtp_configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Configure SMTP email delivery (MAIL_SERVER/MAIL_USERNAME/MAIL_PASSWORD) "
                "before enabling email-based two-step verification."
            ),
        )
    user = enable_two_factor(session, current_user)
    codes = generate_two_factor_recovery_codes(session, settings, user)
    serialized = serialize_user(user, settings)
    return TwoFactorEnableResponse(
        **serialized.model_dump(),
        recovery_codes=codes,
    )


@router.post("/two-factor/recovery-codes", response_model=RecoveryCodesResponse)
def regenerate_two_factor_recovery_codes(
    current_user: CurrentUser,
    session: DatabaseSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> RecoveryCodesResponse:
    ensure_auth_configured(settings)
    codes = generate_two_factor_recovery_codes(session, settings, current_user)
    return RecoveryCodesResponse(recovery_codes=codes)


@router.post("/two-factor/disable", response_model=UserResponse)
def disable_two_factor_auth(
    payload: TwoFactorDisableRequest,
    current_user: CurrentUser,
    session: DatabaseSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> UserResponse:
    user = disable_two_factor(session, current_user, payload.password)
    return serialize_user(user, settings)
