from pydantic import BaseModel, ConfigDict, SecretStr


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
