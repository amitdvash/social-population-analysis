from collections.abc import Callable
from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, SecretStr

from src.accounts.constants import (
    EMAIL_MAX_LENGTH,
    PASSWORD_MAX_LENGTH,
    RESET_TOKEN_MAX_LENGTH,
    Role,
)
from src.accounts.service import validate_full_name, validate_new_email, validate_password_format
from src.exceptions import AppError


class LoginIn(BaseModel):
    # No email format check: any wrong input gets the same generic 401 as a wrong password.
    email: str = Field(max_length=EMAIL_MAX_LENGTH)
    password: str = Field(max_length=PASSWORD_MAX_LENGTH)


class ChangePasswordIn(BaseModel):
    current_password: str = Field(max_length=PASSWORD_MAX_LENGTH)
    # Length rules are checked by the service, which returns 400 with the reason.
    new_password: str


class AuthOptionsOut(BaseModel):
    """What the login page may offer; public, so it holds nothing but feature switches."""

    password_reset_enabled: bool


class ForgotPasswordIn(BaseModel):
    # No email format check: every input gets the same 202, so it reveals nothing.
    email: str = Field(max_length=EMAIL_MAX_LENGTH)


class ResetPasswordWithLinkIn(BaseModel):
    token: str = Field(max_length=RESET_TOKEN_MAX_LENGTH)
    # Checked by the service, which returns 400 with the reason, as on a password change.
    new_password: str


class ProfileOut(BaseModel):
    """The logged-in user's own profile."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    full_name: str
    role: Role
    must_change_password: bool


def field_rule(rule: Callable[[str], str]) -> AfterValidator:
    """Apply one of the service's field rules as a validator, so a broken rule is a 422."""

    def check(value: str) -> str:
        try:
            return rule(value)
        except AppError as error:
            raise ValueError(error.message) from error

    return AfterValidator(check)


NewEmail = Annotated[str, field_rule(validate_new_email)]
FullName = Annotated[str, field_rule(validate_full_name)]
TemporaryPassword = Annotated[str, field_rule(validate_password_format)]


class UserOut(BaseModel):
    """A user as the admin sees them."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    full_name: str
    role: Role
    is_active: bool
    must_change_password: bool
    created_at: datetime
    last_login_at: datetime | None


class CreateUserIn(BaseModel):
    email: NewEmail
    full_name: FullName
    role: Role
    temporary_password: TemporaryPassword


class UpdateUserIn(BaseModel):
    """Only the fields to change; a missing or null field stays as it is."""

    email: NewEmail | None = None
    full_name: FullName | None = None
    role: Role | None = None
    is_active: bool | None = None


class ResetPasswordIn(BaseModel):
    temporary_password: TemporaryPassword


class LlmKeyOut(BaseModel):
    """A provider that needs an API key, and the logged-in user's own key for it, masked."""

    model_config = ConfigDict(from_attributes=True)

    provider: str
    label: str
    # E.g. "••••3f9a", or null when no key is saved.
    masked_key: str | None


class SaveLlmKeyIn(BaseModel):
    # Checked by the service, which returns 400 with the reason, as on a password change.
    api_key: SecretStr
