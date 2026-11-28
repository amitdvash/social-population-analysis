from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.orm import Session

from src.accounts import security, service
from src.accounts.constants import SESSION_COOKIE_NAME, SESSION_COOKIE_PATH, SESSION_LIFETIME
from src.accounts.dependencies import get_current_user_allow_password_change
from src.accounts.models import User
from src.accounts.schemas import ChangePasswordIn, LoginIn, ProfileOut
from src.clients.postgres import get_db
from src.config import settings

router = APIRouter(prefix="/api/auth", tags=["auth"])

CurrentUser = Annotated[User, Depends(get_current_user_allow_password_change)]
DB = Annotated[Session, Depends(get_db)]


def set_session_cookie(response: Response, user: User) -> None:
    response.set_cookie(
        SESSION_COOKIE_NAME,
        security.create_session_token(user.id, user.token_version),
        max_age=int(SESSION_LIFETIME.total_seconds()),
        path=SESSION_COOKIE_PATH,
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite="lax",
    )


def client_ip(request: Request) -> str | None:
    # Behind nginx this is the real client, because uvicorn runs with --proxy-headers.
    return request.client.host if request.client else None


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response, db: DB) -> ProfileOut:
    user = service.authenticate(db, body.email, body.password, client_ip(request))
    set_session_cookie(response, user)
    return ProfileOut.model_validate(user)


# No session check: a revoked or expired cookie must still be cleared from the browser.
@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(response: Response) -> None:
    response.delete_cookie(
        SESSION_COOKIE_NAME,
        path=SESSION_COOKIE_PATH,
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite="lax",
    )


@router.get("/me")
def me(user: CurrentUser) -> ProfileOut:
    return ProfileOut.model_validate(user)


@router.post("/change-password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(
    body: ChangePasswordIn, user: CurrentUser, request: Request, response: Response, db: DB
) -> None:
    user = service.change_password(
        db, user, body.current_password, body.new_password, client_ip(request)
    )
    # The token version changed, so the current session needs a new token to stay in.
    set_session_cookie(response, user)
