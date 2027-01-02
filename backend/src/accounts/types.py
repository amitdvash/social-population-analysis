from typing import Literal

from pydantic import BaseModel, ConfigDict, SecretStr

from src.clients.llm.types import ModelPrice, OfferedModel, Quota


class SessionClaims(BaseModel):
    """What a valid session token says about its user."""

    model_config = ConfigDict(frozen=True)

    user_id: int
    token_version: int


class PasswordResetEmail(BaseModel):
    """A reset link to email to a user once the response is sent."""

    model_config = ConfigDict(frozen=True)

    user_id: int
    email: str
    full_name: str
    # SecretStr, so the link never shows in a repr or a log line.
    link: SecretStr


class LlmKeyStatus(BaseModel):
    """A provider that needs a key, and what its user may see of the one they saved."""

    model_config = ConfigDict(frozen=True)

    provider: str
    label: str
    # None when no key is saved.
    masked_key: str | None


class LlmUsageStatus(BaseModel):
    """What a provider reports about its user's own account there."""

    model_config = ConfigDict(frozen=True)

    # Every model the user can choose there; one in no quota has an unknown amount left.
    models: tuple[OfferedModel, ...]
    quotas: tuple[Quota, ...]
    # None when it is not known.
    is_paid: bool | None


class LlmProviderName(BaseModel):
    """A provider whose models users can turn on and off."""

    model_config = ConfigDict(frozen=True)

    provider: str
    label: str
    sends_posts_out: bool


class LlmModelStatus(BaseModel):
    """A provider's model, and whether this user can choose it for a run."""

    model_config = ConfigDict(frozen=True)

    # The provider's own name for it.
    model: str
    label: str
    price: ModelPrice
    is_tested: bool
    # On for everyone who did not turn it off.
    is_default: bool
    is_on: bool
    # As in ``ListedModel``; None when the provider does not list the model now, or its list could
    # not be read.
    input_price: float | None = None
    output_price: float | None = None
    context_tokens: int | None = None


class LlmModelList(BaseModel):
    """One provider's models: those on for everyone, the user's own, then the rest of its list."""

    model_config = ConfigDict(frozen=True)

    models: tuple[LlmModelStatus, ...]
    # Why the provider's own list could not be read: "missing_key" is the user's to fix in
    # Settings, and "not_ready" may pass by itself.
    unavailable_code: Literal["missing_key", "not_ready"] | None = None
    unavailable_reason: str | None = None
