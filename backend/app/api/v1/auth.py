import logging

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.exceptions import AppException
from app.core.security import (
    create_access_token,
    hash_password,
    password_needs_rehash,
    verify_password,
)
from app.db.session import get_db
from app.models.user import User
from app.schemas.auth import AuthResponse, LoginRequest, RegisterRequest
from app.schemas.common import MessageResponse
from app.schemas.user import UserProfileResponse

logger = logging.getLogger("ruru.auth")
router = APIRouter(prefix="/auth", tags=["Authentication"])


def set_auth_cookie(response: Response, token: str) -> None:
    """Attach the signed JWT in an HttpOnly cookie."""
    settings = get_settings()
    response.set_cookie(
        key=settings.auth_cookie_name,
        value=token,
        max_age=settings.jwt_access_token_expire_minutes * 60,
        httponly=True,
        secure=settings.auth_cookie_secure,
        samesite=settings.auth_cookie_samesite,
        path="/",
    )


def clear_auth_cookie(response: Response) -> None:
    """Clear the authentication cookie on logout."""
    settings = get_settings()
    response.delete_cookie(
        key=settings.auth_cookie_name,
        path="/",
        httponly=True,
        secure=settings.auth_cookie_secure,
        samesite=settings.auth_cookie_samesite,
    )


@router.post(
    "/register",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user account",
)
def register(
    payload: RegisterRequest,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthResponse:
    """Create a new user account, hash its password with Argon2, and issue a session cookie."""
    existing = db.scalar(select(User).where(User.email == payload.email))
    if existing is not None:
        raise AppException(
            message="An account with this email address already exists.",
            status_code=status.HTTP_409_CONFLICT,
            code="email_already_registered",
        )

    user = User(
        full_name=payload.full_name,
        email=payload.email,
        hashed_password=hash_password(payload.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token(user_id=user.id, token_version=user.token_version)
    set_auth_cookie(response, token)
    logger.info("Registered new user id=%s", user.id)

    return AuthResponse(
        message="Account created successfully.",
        user=UserProfileResponse.model_validate(user),
    )


@router.post(
    "/login",
    response_model=AuthResponse,
    summary="Log in with email and password",
)
def login(
    payload: LoginRequest,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthResponse:
    """Authenticate an existing user and issue an HttpOnly JWT cookie."""
    user = db.scalar(select(User).where(User.email == payload.email))
    if user is None or not verify_password(payload.password, user.hashed_password):
        raise AppException(
            message="Invalid email or password.",
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="invalid_credentials",
        )

    if not user.is_active:
        raise AppException(
            message="This account has been deactivated.",
            status_code=status.HTTP_403_FORBIDDEN,
            code="account_inactive",
        )

    if password_needs_rehash(user.hashed_password):
        user.hashed_password = hash_password(payload.password)
        db.add(user)
        db.commit()
        db.refresh(user)

    token = create_access_token(user_id=user.id, token_version=user.token_version)
    set_auth_cookie(response, token)
    logger.info("User logged in id=%s", user.id)

    return AuthResponse(
        message="Logged in successfully.",
        user=UserProfileResponse.model_validate(user),
    )


@router.post(
    "/logout",
    response_model=MessageResponse,
    summary="Log out current user",
)
def logout(response: Response) -> MessageResponse:
    """Clear the session authentication cookie."""
    clear_auth_cookie(response)
    return MessageResponse(message="Logged out successfully.")


@router.get(
    "/me",
    response_model=UserProfileResponse,
    summary="Get authenticated user session profile",
)
def get_me(current_user: User = Depends(get_current_user)) -> UserProfileResponse:
    """Return the currently authenticated user's profile."""
    return UserProfileResponse.model_validate(current_user)
