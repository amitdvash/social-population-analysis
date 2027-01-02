from collections.abc import Callable
from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, SecretStr

from src.accounts.constants import (
    EMAIL_MAX_LENGTH,
    LLM_PROVIDER_MAX_LENGTH,
    PASSWORD_MAX_LENGTH,
    RESET_TOKEN_MAX_LENGTH,
    Role,
)
from src.accounts.service import validate_full_name, validate_new_email, validate_password_format
from src.clients.llm.listed import MODEL_NAME_MAX_LENGTH
from src.clients.llm.types import ModelPrice, QuotaUnit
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


class LlmModelNameOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    model: str
    label: str


class LlmQuotaOut(BaseModel):
    """How much of one limit is left on the user's account at the provider."""

    model_config = ConfigDict(from_attributes=True)

    # The ``model`` of each one that shares the limit.
    models: list[str]
    unit: QuotaUnit
    # Both null: the provider says that no limit is set.
    limit: float | None
    remaining: float | None
    # When the whole limit is available again, or null when it never is.
    resets_at: datetime | None
    # When an earlier reply gave the numbers, or null when they were read just now.
    read_at: datetime | None


class LlmUsageOut(BaseModel):
    """What a provider reports about the logged-in user's own account there."""

    model_config = ConfigDict(from_attributes=True)

    # Every model the user can choose there; one in no quota has an unknown amount left.
    models: list[LlmModelNameOut]
    quotas: list[LlmQuotaOut]
    # Null when it is not known.
    is_paid: bool | None


class LlmProviderOut(BaseModel):
    """A provider whose models the user can turn on and off, which may be a local one."""

    model_config = ConfigDict(from_attributes=True)

    provider: str
    label: str
    sends_posts_out: bool


class LlmModelOut(BaseModel):
    """A provider's model, and whether the logged-in user can choose it for a run."""

    model_config = ConfigDict(from_attributes=True)

    model: str
    label: str
    price: ModelPrice
    # False when we never ran a questionnaire on it: it may not return the format a run needs, and
    # the quality of its scores is unknown.
    is_tested: bool
    # On for everyone who did not turn it off.
    is_default: bool
    is_on: bool
    # In USD for a million tokens. Null when the provider does not say, like the context.
    input_price: float | None
    output_price: float | None
    context_tokens: int | None


class LlmModelListOut(BaseModel):
    """One provider's models: those on for everyone, the user's own, then the rest of its list."""

    model_config = ConfigDict(from_attributes=True)

    models: list[LlmModelOut]
    # Why the provider's list could not be read, so the rest of it is missing: "missing_key" is
    # the user's to fix, and "not_ready" may pass by itself.
    unavailable_code: Literal["missing_key", "not_ready"] | None
    unavailable_reason: str | None


class TurnOnLlmModelIn(BaseModel):
    provider: str = Field(max_length=LLM_PROVIDER_MAX_LENGTH)
    model: str = Field(max_length=MODEL_NAME_MAX_LENGTH)
