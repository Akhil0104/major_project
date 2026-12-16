from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.api.dependencies import DatabaseSession
from app.core.config import Settings, get_settings
from app.db.models import User
from app.db.session import commit_session
from app.schemas.auth import Credentials, TokenResponse, UserResponse
from app.services.auth import create_access_token, hash_password, verify_password

router = APIRouter(prefix="/auth", tags=["auth"])


def build_token_response(user: User, settings: Settings) -> TokenResponse:
    token, expires_in = create_access_token(user, settings)
    return TokenResponse(
        access_token=token,
        expires_in=expires_in,
        user=UserResponse(id=str(user.id), email=user.email),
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
    return build_token_response(user, settings)


@router.post("/login", response_model=TokenResponse)
def login(
    credentials: Credentials,
    session: DatabaseSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> TokenResponse:
    ensure_auth_configured(settings)
    email = str(credentials.email).strip().lower()
    user = session.scalar(select(User).where(User.email == email))
    if user is None or not verify_password(credentials.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email or password is incorrect.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return build_token_response(user, settings)
