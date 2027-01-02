from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Request, Response, status
from sqlalchemy.orm import Session

from src.accounts import security, service
from src.accounts.constants import (
    PASSWORD_RESET_FEATURE,
    SESSION_COOKIE_NAME,
    SESSION_COOKIE_PATH,
    SESSION_LIFETIME,
)
from src.accounts.dependencies import (
    get_current_user,
    get_current_user_allow_password_change,
    require_admin,
)
from src.accounts.models import User
from src.accounts.schemas import (
    AuthOptionsOut,
    ChangePasswordIn,
    CreateUserIn,
    ForgotPasswordIn,
    LlmKeyOut,
    LlmModelListOut,
    LlmProviderOut,
    LlmUsageOut,
    LoginIn,
    ProfileOut,
    ResetPasswordIn,
    ResetPasswordWithLinkIn,
    SaveLlmKeyIn,
    TurnOnLlmModelIn,
    UpdateUserIn,
    UserOut,
)
from src.clients.postgres import get_db
from src.config import settings
from src.features import status as feature_status
from src.features.dependencies import require_feature
from src.shared.schemas import Page, PageParams

router = APIRouter(prefix="/api/auth", tags=["auth"])
admin_router = APIRouter(prefix="/api/admin/users", tags=["admin"])
# The logged-in user's own keys only: no path or parameter names another user, so an admin
# cannot reach anyone else's.
llm_keys_router = APIRouter(prefix="/api/llm-keys", tags=["llm-keys"])
# The models of outside providers that the logged-in user can choose, for every analysis.
llm_models_router = APIRouter(prefix="/api/llm-models", tags=["llm-models"])

CurrentUser = Annotated[User, Depends(get_current_user_allow_password_change)]
ReadyUser = Annotated[User, Depends(get_current_user)]
Admin = Annotated[User, Depends(require_admin)]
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


@router.get("/options")
def options(db: DB) -> AuthOptionsOut:
    return AuthOptionsOut(
        password_reset_enabled=feature_status.is_usable(db, PASSWORD_RESET_FEATURE)
    )


# The email goes out after the response, so it takes as long whether or not the email exists.
@router.post(
    "/forgot-password",
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(require_feature(PASSWORD_RESET_FEATURE))],
)
def forgot_password(
    body: ForgotPasswordIn, request: Request, background_tasks: BackgroundTasks, db: DB
) -> None:
    reset = service.request_password_reset(db, body.email, client_ip(request))
    if reset is not None:
        background_tasks.add_task(service.send_password_reset_email, reset)


@router.post(
    "/reset-password",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_feature(PASSWORD_RESET_FEATURE))],
)
def reset_password_with_link(body: ResetPasswordWithLinkIn, request: Request, db: DB) -> None:
    service.reset_password_with_link(db, body.token, body.new_password, client_ip(request))


@admin_router.get("")
def list_users(
    params: Annotated[PageParams, Query()], admin: Admin, db: DB, include_inactive: bool = False
) -> Page[UserOut]:
    users, total = service.list_users(
        db, params.page, params.page_size, include_inactive=include_inactive
    )
    return Page(
        items=[UserOut.model_validate(user) for user in users],
        total=total,
        page=params.page,
        page_size=params.page_size,
    )


@admin_router.post("", status_code=status.HTTP_201_CREATED)
def create_user(body: CreateUserIn, admin: Admin, request: Request, db: DB) -> UserOut:
    user = service.create_user(
        db,
        admin,
        body.email,
        body.full_name,
        body.role,
        body.temporary_password,
        client_ip(request),
    )
    return UserOut.model_validate(user)


@admin_router.patch("/{user_id}")
def update_user(
    user_id: int, body: UpdateUserIn, admin: Admin, request: Request, db: DB
) -> UserOut:
    user = service.update_user(
        db,
        admin,
        user_id,
        email=body.email,
        full_name=body.full_name,
        role=body.role,
        is_active=body.is_active,
        client_ip=client_ip(request),
    )
    return UserOut.model_validate(user)


@admin_router.post("/{user_id}/reset-password", status_code=status.HTTP_204_NO_CONTENT)
def reset_password(
    user_id: int, body: ResetPasswordIn, admin: Admin, request: Request, db: DB
) -> None:
    service.reset_password(db, admin, user_id, body.temporary_password, client_ip(request))


@llm_keys_router.get("")
def list_llm_keys(user: ReadyUser, db: DB) -> list[LlmKeyOut]:
    return [LlmKeyOut.model_validate(key) for key in service.list_llm_keys(db, user)]


@llm_keys_router.put("/{provider}")
def save_llm_key(
    provider: str, body: SaveLlmKeyIn, user: ReadyUser, request: Request, db: DB
) -> LlmKeyOut:
    saved = service.save_llm_key(db, user, provider, body.api_key, client_ip(request))
    return LlmKeyOut.model_validate(saved)


@llm_keys_router.delete("/{provider}", status_code=status.HTTP_204_NO_CONTENT)
def remove_llm_key(provider: str, user: ReadyUser, request: Request, db: DB) -> None:
    service.remove_llm_key(db, user, provider, client_ip(request))


@llm_keys_router.get("/{provider}/usage")
def get_llm_usage(provider: str, user: ReadyUser, db: DB) -> LlmUsageOut:
    return LlmUsageOut.model_validate(service.get_llm_usage(db, user, provider))


@llm_models_router.get("")
def list_llm_model_providers(user: ReadyUser) -> list[LlmProviderOut]:
    return [
        LlmProviderOut.model_validate(provider) for provider in service.list_llm_model_providers()
    ]


@llm_models_router.get("/{provider}")
def list_llm_models(provider: str, user: ReadyUser, db: DB) -> LlmModelListOut:
    return LlmModelListOut.model_validate(service.list_llm_models(db, user, provider))


# The model is in the body or the query, never in the path: its name may have "/" and ":".
@llm_models_router.post("", status_code=status.HTTP_204_NO_CONTENT)
def turn_on_llm_model(body: TurnOnLlmModelIn, user: ReadyUser, db: DB) -> None:
    service.turn_on_llm_model(db, user, body.provider, body.model)


@llm_models_router.delete("", status_code=status.HTTP_204_NO_CONTENT)
def turn_off_llm_model(provider: str, model: str, user: ReadyUser, db: DB) -> None:
    service.turn_off_llm_model(db, user, provider, model)
