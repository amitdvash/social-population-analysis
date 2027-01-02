from src.exceptions import AppError, RunStoppingError


class InvalidCredentialsError(AppError):
    """Wrong password, unknown email or deactivated account; deliberately one error."""

    status_code = 401
    code = "invalid_credentials"

    def __init__(self) -> None:
        super().__init__("Incorrect email or password.")


class NotAuthenticatedError(AppError):
    """No session cookie, or one that is invalid, expired or revoked."""

    status_code = 401
    code = "not_authenticated"

    def __init__(self) -> None:
        super().__init__("Not logged in, or the session has expired.")


class PasswordChangeRequiredError(AppError):
    """The user must change their temporary password before doing anything else."""

    status_code = 403
    code = "password_change_required"

    def __init__(self) -> None:
        super().__init__("Change your password to continue.")


class AdminRequiredError(AppError):
    """The endpoint is for admins only."""

    status_code = 403
    code = "admin_required"

    def __init__(self) -> None:
        super().__init__("Only an admin can do this.")


class WrongPasswordError(AppError):
    """The current password given to change the password is wrong."""

    status_code = 400
    code = "wrong_password"

    def __init__(self) -> None:
        super().__init__("The current password is incorrect.")


class InvalidPasswordError(AppError):
    """A new password breaks the password rules."""

    status_code = 400
    code = "invalid_password"


class InvalidAccountFieldError(AppError):
    """An email or full name for a new account breaks the field rules."""

    status_code = 400
    code = "invalid_field"


class EmailTakenError(AppError):
    """Another user already has this email."""

    status_code = 409
    code = "email_taken"

    def __init__(self) -> None:
        super().__init__("A user with this email already exists.")


class UserNotFoundError(AppError):
    """No user with this id."""

    status_code = 404
    code = "user_not_found"

    def __init__(self) -> None:
        super().__init__("User not found.")


class LastActiveAdminError(AppError):
    """The change would leave the platform without an active admin."""

    status_code = 400
    code = "last_active_admin"

    def __init__(self) -> None:
        super().__init__("The platform must keep at least one active admin.")


class InvalidResetLinkError(AppError):
    """A reset link that is unknown, expired, used, superseded or for a deactivated user."""

    status_code = 400
    code = "invalid_reset_link"

    def __init__(self) -> None:
        super().__init__("Invalid or expired link.")


class UnknownLlmProviderError(AppError):
    """No LLM provider has this name, or the installation does not allow it."""

    status_code = 404
    code = "unknown_llm_provider"

    def __init__(self) -> None:
        super().__init__("This LLM provider is not available here.")


class LlmKeyNotNeededError(AppError):
    """The provider works without an API key, so there is none to save, remove or read."""

    status_code = 400
    code = "llm_key_not_needed"

    def __init__(self, label: str) -> None:
        super().__init__(f"{label} does not need an API key.")


class LlmModelNotOfferedError(AppError):
    """The provider does not offer the model, or it does not fit what the platform needs."""

    status_code = 422
    code = "llm_model_not_offered"

    def __init__(self, label: str) -> None:
        super().__init__(
            f"{label} does not offer this model in a form the platform can use. "
            "Choose one from the list in Settings > LLM account."
        )


class InvalidLlmKeyError(AppError):
    """The submitted value cannot be an API key; the message never quotes it."""

    status_code = 400
    code = "invalid_llm_key"


class UnreadableLlmKeyError(RunStoppingError):
    """A saved key does not decrypt, e.g. because ``API_KEYS_SECRET`` changed."""

    status_code = 409
    code = "unreadable_llm_key"

    def __init__(self, label: str) -> None:
        super().__init__(
            f"Your saved {label} API key can no longer be read. "
            "Enter it again in Settings, on the LLM account tab."
        )
