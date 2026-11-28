from typing import Annotated

from fastapi import Cookie, Depends
from sqlalchemy.orm import Session

from src.accounts import security, service
from src.accounts.constants import SESSION_COOKIE_NAME, Role
from src.accounts.exceptions import (
    AdminRequiredError,
    NotAuthenticatedError,
    PasswordChangeRequiredError,
)
from src.accounts.models import User
from src.clients.postgres import get_db


def get_current_user_allow_password_change(
    db: Annotated[Session, Depends(get_db)],
    session_token: Annotated[str | None, Cookie(alias=SESSION_COOKIE_NAME)] = None,
) -> User:
    """Return the logged-in user, even one who still has to change their password.

    Only for the endpoints that user may reach: my profile, change password, logout.
    Everything else uses ``get_current_user``.
    """
    claims = security.decode_session_token(session_token) if session_token else None
    user = service.get_session_user(db, claims) if claims else None
    if user is None:
        raise NotAuthenticatedError()
    return user


def get_current_user(
    user: Annotated[User, Depends(get_current_user_allow_password_change)],
) -> User:
    """Return the logged-in user, who has already replaced their temporary password."""
    if user.must_change_password:
        raise PasswordChangeRequiredError()
    return user


def require_admin(user: Annotated[User, Depends(get_current_user)]) -> User:
    """Return the logged-in user if they are an admin."""
    if user.role != Role.ADMIN:
        raise AdminRequiredError()
    return user
