from src.exceptions import AppError


class LLMNotConfiguredError(AppError):
    """The server has no credentials for the provider."""

    status_code = 503
    code = "llm_not_configured"

    def __init__(self) -> None:
        super().__init__("The language model service is not configured on the server.")


class LLMRequestError(AppError):
    """The provider refused the request or stayed unavailable."""

    status_code = 502
    code = "llm_request_failed"
