import logging

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.api.v1.auth import set_auth_cookie
from app.core.exceptions import AppException
from app.core.security import create_access_token, hash_password, verify_password
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import MessageResponse
from app.schemas.user import (
    PasswordChangeRequest,
    UserProfileResponse,
    UserProfileUpdateRequest,
)

logger = logging.getLogger("ruru.users")
router = APIRouter(prefix="/users", tags=["Users"])


@router.get(
    "/me",
    response_model=UserProfileResponse,
    summary="Get current user profile",
)
def get_my_profile(current_user: User = Depends(get_current_user)) -> UserProfileResponse:
    """Return the authenticated user's profile."""
    return UserProfileResponse.model_validate(current_user)


@router.patch(
    "/me",
    response_model=UserProfileResponse,
    summary="Update current user profile",
)
def update_my_profile(
    payload: UserProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserProfileResponse:
    """Update profile fields strictly for the authenticated user."""
    update_data = payload.model_dump(exclude_unset=True)

    if "email" in update_data and update_data["email"] is not None:
        new_email = update_data["email"]
        if new_email != current_user.email:
            conflict = db.scalar(
                select(User).where(User.email == new_email, User.id != current_user.id)
            )
            if conflict is not None:
                raise AppException(
                    message="This email address is already associated with another account.",
                    status_code=status.HTTP_409_CONFLICT,
                    code="email_already_registered",
                )

    for field, value in update_data.items():
        setattr(current_user, field, value)

    db.add(current_user)
    db.commit()
    db.refresh(current_user)
    logger.info("Updated profile for user id=%s", current_user.id)

    return UserProfileResponse.model_validate(current_user)


@router.post(
    "/me/password",
    response_model=MessageResponse,
    summary="Change current user password",
)
def change_my_password(
    payload: PasswordChangeRequest,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    """Verify current password, store a new Argon2 hash, and rotate token version."""
    if not verify_password(payload.current_password, current_user.hashed_password):
        raise AppException(
            message="Current password is incorrect.",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="incorrect_current_password",
        )

    if payload.current_password == payload.new_password:
        raise AppException(
            message="New password must be different from your current password.",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="password_unchanged",
        )

    current_user.hashed_password = hash_password(payload.new_password)
    current_user.token_version += 1
    db.add(current_user)
    db.commit()
    db.refresh(current_user)

    # Re-issue cookie with rotated token_version so current session remains active
    # while all older tokens are immediately invalidated.
    new_token = create_access_token(
        user_id=current_user.id,
        token_version=current_user.token_version,
    )
    set_auth_cookie(response, new_token)
    logger.info("Changed password and rotated token version for user id=%s", current_user.id)

    return MessageResponse(message="Password updated successfully.")
