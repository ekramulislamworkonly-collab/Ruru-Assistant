import uuid

import jwt
from fastapi import Depends, Request, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AppException
from app.core.security import decode_access_token
from app.db.session import get_db
from app.models.user import User


def _extract_token(request: Request) -> str | None:
    """Read JWT from the HttpOnly auth cookie, falling back to Authorization Bearer header."""
    settings = get_settings()
    cookie_token = request.cookies.get(settings.auth_cookie_name)
    if cookie_token:
        return cookie_token

    auth_header = request.headers.get("Authorization")
    if auth_header and auth_header.lower().startswith("bearer "):
        return auth_header[7:].strip()

    return None


def get_current_user(
    request: Request,
    db: Session = Depends(get_db),
) -> User:
    """Resolve and validate the currently authenticated user from JWT credentials."""
    token = _extract_token(request)
    if not token:
        raise AppException(
            message="Authentication credentials were not provided.",
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="not_authenticated",
        )

    try:
        payload = decode_access_token(token)
        user_id = uuid.UUID(str(payload["sub"]))
        token_version = int(payload["ver"])
    except (jwt.ExpiredSignatureError, jwt.InvalidTokenError, ValueError, KeyError) as exc:
        raise AppException(
            message="Invalid or expired authentication token.",
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="invalid_token",
        ) from exc

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise AppException(
            message="User account is unavailable or inactive.",
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="user_inactive",
        )

    if user.token_version != token_version:
        raise AppException(
            message="Session has expired due to security changes. Please log in again.",
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="token_revoked",
        )

    return user
