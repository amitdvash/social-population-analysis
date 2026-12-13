from src.exceptions import AppError


class LLMRequestError(AppError):
    """The provider refused the request or stayed unavailable."""

    status_code = 502
    code = "llm_request_failed"
