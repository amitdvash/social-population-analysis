from src.exceptions import AppError


class LLMRequestError(AppError):
    """The provider refused the request or stayed unavailable."""

    status_code = 502
    code = "llm_request_failed"


class LLMUnavailableError(LLMRequestError):
    """The provider did not answer or failed; the same request may succeed later."""


class LLMTimeoutError(LLMRequestError):
    """The provider took this request but did not finish it in time; shorter ones may."""


class PromptTooLongError(LLMRequestError):
    """The prompt does not fit in the model's context window; other prompts may."""
