from datetime import datetime

from src.exceptions import AppError, RunStoppingError


def _in_utc(time: datetime) -> str:
    """The run page finds times in this format and shows them in the user's time zone (run.ts)."""
    return f"{time:%d %b %Y, %H:%M} UTC"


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


class PostsRefusedError(LLMRequestError):
    """A content filter refused this prompt; other prompts may pass."""


class LLMQuotaUsedUpError(LLMRequestError, RunStoppingError):
    """The user's account at the provider reached a limit that a short wait does not lift."""

    status_code = 429
    code = "llm_quota_used_up"

    def __init__(self, label: str, retry_at: datetime) -> None:
        super().__init__(
            f"Your {label} account reached its usage limit. Resume the run after "
            f"{_in_utc(retry_at)}; it continues where it stopped."
        )


class LLMModelBusyError(LLMRequestError, RunStoppingError):
    """The company that runs the model for the provider refused; the user's account is fine."""

    status_code = 503
    code = "llm_model_busy"

    def __init__(self, label: str, retry_at: datetime | None) -> None:
        when = "in a few minutes" if retry_at is None else f"after {_in_utc(retry_at)}"
        super().__init__(
            f"The company that runs this model for {label} is busy and refused the requests. "
            f"This is not your account's limit. Try to resume the run {when}, or start a run "
            "with another model."
        )


class LLMNoCreditError(LLMRequestError, RunStoppingError):
    """The user's account or key has no credit left at the provider."""

    status_code = 402
    code = "llm_no_credit"

    def __init__(self, label: str) -> None:
        super().__init__(
            f"Your {label} account or API key has no credit left. Add credit there or raise the "
            "key's limit, then resume the run."
        )


class LLMKeyRejectedError(LLMRequestError, RunStoppingError):
    """The provider does not accept the user's key."""

    status_code = 409
    code = "llm_key_rejected"

    def __init__(self, label: str) -> None:
        super().__init__(
            f"{label} rejected your API key. Save a valid one in Settings > LLM account, then "
            "resume the run."
        )


class LLMKeyMissingError(LLMRequestError, RunStoppingError):
    """The provider needs the user's own key, and they saved none."""

    status_code = 409
    code = "llm_key_missing"

    def __init__(self, label: str) -> None:
        super().__init__(
            f"This model needs your own {label} API key. Add it in Settings > LLM account."
        )


class LLMModelUnavailableError(AppError):
    """The model is on the list, but cannot answer now."""

    status_code = 503
    code = "llm_model_unavailable"

    def __init__(self, reason: str) -> None:
        super().__init__(f"{reason} Try again later.")
