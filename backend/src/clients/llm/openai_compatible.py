import logging
import re
import time
from collections.abc import Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, ClassVar, override

import httpx
from pydantic import BaseModel, JsonValue, SecretStr, ValidationError
from redis.exceptions import RedisError

from src.clients.llm.base import LLMProvider
from src.clients.llm.exceptions import (
    LLMKeyMissingError,
    LLMKeyRejectedError,
    LLMModelBusyError,
    LLMNoCreditError,
    LLMQuotaUsedUpError,
    LLMRequestError,
    LLMTimeoutError,
    LLMUnavailableError,
    PostsRefusedError,
    PromptTooLongError,
)
from src.clients.llm.rate_limit import WINDOW, KeyRateLimiter
from src.clients.llm.reply_usage import read_reply_usage, save_reply_usage
from src.clients.llm.types import BYTES_PER_TOKEN, FreePlanLimits, LLMReply, LLMUsage
from src.config import settings

logger = logging.getLogger(__name__)

# Of the reasoning and the reply together: a questionnaire of 50 items needs about 600 for its
# reply. With the longest prompt it stays under Groq's free 8,000 tokens a minute.
MAX_REPLY_TOKENS = 2048
# Seconds one call may wait for a limit, from its start. Two runs on one free key, whose
# prompts each fill a minute, take turns, so each waits up to two windows.
MAX_WAIT = 2 * WINDOW
# Seconds one call may take in all, whatever the provider does. A questionnaire makes up to 4
# calls for an author, with 40 seconds between them, and a batch must end within 10 minutes
# (ADR 0005).
MAX_CALL_SECONDS = 139
# For one request with a provider's default options and a prompt of the usual length. A slower one
# may use the whole call.
REQUEST_SECONDS = 60
# Over the longest prompt of an analysis with its default settings, about 14,000 bytes.
LONG_PROMPT_BYTES = 20_000
CONNECT_SECONDS = 10
# In all, for one of the provider's lists: a page or a call waits for it.
LIST_SECONDS = 10
# More than any provider's list or reply takes, so a broken one cannot fill the memory.
MAX_RESPONSE_BYTES = 32 * 1024 * 1024
# Seconds to wait after a limit that comes without a time; doubled each time.
FIRST_BACKOFF = 5
# An epoch time over this is in milliseconds.
_LATEST_EPOCH_SECONDS = 10**11
# Every request has the same form, so these are about the model it names. No provider documents a
# code that tells which part the model does not support.
_UNSUPPORTED_REQUEST = (httpx.codes.BAD_REQUEST, httpx.codes.UNPROCESSABLE_ENTITY)
# What OpenRouter's 403 has in its metadata when it is about the prompt and not the key: the
# reasons of a moderation flag, the patterns a guardrail found, or one of these error types.
_REFUSED_PROMPT_KEYS = {"reasons", "patterns"}
_REFUSED_PROMPT_TYPES = ("content_policy_violation", "refusal")


class _Error(BaseModel):
    """The part of an error that is read; never its message, which may quote the posts.

    The metadata may quote them too, so no value of it is logged or shown.
    """

    code: int | str | None = None
    metadata: dict[str, Any] | None = None


class _Message(BaseModel):
    content: str | None = None


class _Choice(BaseModel):
    message: _Message = _Message()
    error: _Error | None = None


class _ChatResponse(BaseModel):
    model: str | None = None
    choices: list[_Choice] = []
    error: _Error | None = None


@dataclass
class _Answer:
    """What came back: a reply, or the status and details of a failure."""

    status: int
    headers: dict[str, str]
    reply: LLMReply | None = None
    error: _Error = field(default_factory=_Error)


class OpenAICompatibleProvider(LLMProvider):
    """An outside provider that speaks OpenAI's chat format, used with each user's own key.

    A subclass gives the address, the label and the recommended models, and what differs from
    the defaults here.
    """

    needs_api_key = True
    sends_posts_out = True
    options: ClassVar[dict[str, JsonValue]] = {
        "temperature": 0,
        "max_tokens": MAX_REPLY_TOKENS,
        "response_format": {"type": "json_object"},
    }

    base_url: ClassVar[str]
    # The response header with the account's tokens per minute. More than the free plan
    # allows means a paid plan, whose limits are not known here.
    tokens_per_minute_header: ClassVar[str | None] = None
    # Whether every reply's x-ratelimit-*-requests headers count the model's requests of the
    # day. Elsewhere they may count those of a minute, so a provider has to say so.
    reports_daily_requests: ClassVar[bool] = False
    # For a provider that passes requests on: a 429 is from the company that runs the model when
    # it has neither this response header nor a "limit_source" in its metadata.
    account_limit_header: ClassVar[str | None] = None
    # For a provider that passes requests on: what to tell users when no company may take one.
    no_host_message: ClassVar[str | None] = None

    def __init__(self, transport: httpx.BaseTransport | None = None) -> None:
        self._client = httpx.Client(base_url=self.base_url, transport=transport)

    @property
    @override
    def repeats_replies(self) -> bool:
        """See ``LLMProvider.repeats_replies``. The version or the host may change at any time."""
        return False

    @override
    def complete(
        self,
        *,
        model: str,
        system: str,
        user: str,
        options: Mapping[str, JsonValue],
        api_key: SecretStr | None = None,
    ) -> LLMReply:
        """See ``LLMProvider.complete``. Waits up to ``MAX_WAIT`` for the account's limits.

        Raises:
            LLMKeyMissingError, LLMKeyRejectedError: there is no key, or it is not accepted.
            LLMQuotaUsedUpError: a limit needs a longer wait.
            LLMModelBusyError: the company that runs the model kept refusing.
            LLMNoCreditError: the account or the key has no credit left.
            PostsRefusedError: a content filter refused this prompt.
        """
        if api_key is None:
            raise LLMKeyMissingError(self.label)
        free_plan = self.free_plan_of(model)
        limiter = KeyRateLimiter(self.label, api_key, free_plan)
        started = time.monotonic()
        prompt_bytes = len(system.encode()) + len(user.encode())
        body: dict[str, Any] = {
            "model": model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            **options,
        }
        reply_tokens = _max_reply_tokens(options)
        tokens = prompt_bytes // BYTES_PER_TOKEN + reply_tokens
        is_slow = reply_tokens > _max_reply_tokens(self.options) or prompt_bytes > LONG_PROMPT_BYTES
        request_seconds = MAX_CALL_SECONDS if is_slow else REQUEST_SECONDS
        wait = limiter.reserve(time.time(), tokens, MAX_WAIT)
        backoff = FIRST_BACKOFF
        while True:
            if time.monotonic() - started + wait > MAX_WAIT:
                raise LLMQuotaUsedUpError(self.label, _time_after(wait))
            time.sleep(wait)
            time_left = started + MAX_CALL_SECONDS - time.monotonic()
            answer = self._send(body, api_key, min(request_seconds, time_left))
            is_paid = self._is_paid_plan(free_plan, answer.headers)
            if is_paid:
                limiter.record_paid_plan()
            if self.reports_daily_requests:
                save_reply_usage(self.label, api_key, model, answer.headers, is_paid)
            if answer.reply is not None:
                return answer.reply
            if not _is_limit(answer):
                raise self._failure(model, answer)
            stated_wait = _stated_wait(answer.headers)
            is_host_busy = self._is_host_busy(answer)
            wait = backoff if stated_wait is None else stated_wait
            if is_host_busy:
                # A busy company may state a few seconds again and again, and each request may
                # count against the account's daily limit.
                wait = max(wait, backoff)
            backoff *= 2
            if time.monotonic() - started + wait > MAX_WAIT:
                if is_host_busy:
                    retry_at = (
                        _time_after(stated_wait)
                        if stated_wait is not None and stated_wait > MAX_WAIT
                        else None
                    )
                    raise LLMModelBusyError(self.label, retry_at)
                if stated_wait is None:
                    # A used-up quota comes with a time. Without one the model may only be busy.
                    # Not LLMUnavailableError: the questionnaire would ask again at once, and
                    # each request may count against a daily limit.
                    raise LLMRequestError(
                        f"{self.label} kept refusing requests: the model is busy, or your "
                        "account reached a limit. Resume the run later."
                    )
                raise LLMQuotaUsedUpError(self.label, _time_after(stated_wait))
            if is_host_busy:
                # Not for every run on the key: their models may run at other companies.
                time.sleep(wait)
            else:
                limiter.pause(time.time(), wait)
            # A new place, after the pause: the runs on this key then stay in step with the
            # provider, which counts the retry when it arrives.
            wait = limiter.reserve(time.time(), tokens, MAX_WAIT - (time.monotonic() - started))

    @override
    def parallel_requests(self, model: str, api_key: SecretStr | None) -> int:
        """See ``LLMProvider.parallel_requests``.

        One on a free plan, which fits a few requests a minute: the others would wait for a place
        longer than ``MAX_WAIT``, and stop the run as if the quota were used up.
        """
        if api_key is None:
            return 1
        limiter = KeyRateLimiter(self.label, api_key, self.free_plan_of(model))
        try:
            return 1 if limiter.is_limited() else settings.llm_parallel_requests
        except RedisError as error:
            # Not raised: that would lose the replies on their way. The next request needs Redis
            # too, and its failure ends the run only after they are saved.
            logger.warning("The %s plan could not be read: %s", self.label, type(error).__name__)
            return 1

    @override
    def unavailable_reason(self, model: str) -> str | None:
        return None

    @override
    def model_revision(self, model: str) -> str | None:
        return None

    @override
    def usage(self, api_key: SecretStr, models: Sequence[str]) -> LLMUsage:
        """See ``LLMProvider.usage``. Here it is what the last replies said."""
        if not self.reports_daily_requests:
            return LLMUsage()
        return read_reply_usage(self.label, api_key, models)

    def _is_host_busy(self, answer: _Answer) -> bool:
        return (
            self.account_limit_header is not None
            and answer.status == httpx.codes.TOO_MANY_REQUESTS
            and self.account_limit_header not in answer.headers
            and "limit_source" not in (answer.error.metadata or {})
        )

    def _is_paid_plan(self, plan: FreePlanLimits | None, headers: Mapping[str, str]) -> bool | None:
        """Return whether the account pays, or None if the headers do not tell."""
        if plan is None or plan.tokens_per_minute is None or self.tokens_per_minute_header is None:
            return None
        limit = headers.get(self.tokens_per_minute_header, "")
        if not limit.isdecimal():
            return None
        if plan.most_free_tokens_per_minute is not None:
            return True if int(limit) > plan.most_free_tokens_per_minute else None
        return int(limit) > plan.tokens_per_minute

    def _send(self, body: dict[str, Any], api_key: SecretStr, seconds: float) -> _Answer:
        return self._read(*self._request("POST", "/chat/completions", api_key, seconds, body))

    def _get(self, path: str, api_key: SecretStr | None, seconds: float, missing: str) -> bytes:
        """Return the content at this path; ``missing`` names it in the error."""
        response, content = self._request("GET", path, api_key, seconds)
        if response.status_code == httpx.codes.UNAUTHORIZED:
            raise LLMKeyRejectedError(self.label)
        if not response.is_success:
            logger.warning(
                "%s answered %s when asked for %s", self.label, response.status_code, path
            )
            raise LLMUnavailableError(f"{self.label} did not report {missing}.")
        return content

    def _request(
        self,
        method: str,
        path: str,
        api_key: SecretStr | None,
        seconds: float,
        body: dict[str, Any] | None = None,
    ) -> tuple[httpx.Response, bytes]:
        """Return the response and its content, or raise when they take over ``seconds``."""
        failure: LLMRequestError
        # httpx limits only each wait for the next bytes, so the whole exchange has a thread of
        # its own, which is left behind when the time is over.
        executor = ThreadPoolExecutor(max_workers=1)
        try:
            return executor.submit(self._exchange, method, path, api_key, seconds, body).result(
                timeout=seconds
            )
        except (httpx.ReadTimeout, TimeoutError):
            failure = LLMTimeoutError(f"{self.label} took too long to answer.")
        except httpx.RequestError:
            failure = LLMUnavailableError(f"{self.label} could not be reached.")
        finally:
            executor.shutdown(wait=False)
        # Raised here, outside the except blocks: httpx's errors hold the request, whose
        # headers have the key, and would be chained.
        raise failure

    def _exchange(
        self,
        method: str,
        path: str,
        api_key: SecretStr | None,
        seconds: float,
        body: dict[str, Any] | None,
    ) -> tuple[httpx.Response, bytes]:
        ends = time.monotonic() + seconds
        content = bytearray()
        headers = {"Authorization": f"Bearer {api_key.get_secret_value()}"} if api_key else {}
        with self._client.stream(
            method,
            path,
            json=body,
            headers=headers,
            timeout=httpx.Timeout(seconds, connect=min(CONNECT_SECONDS, seconds)),
        ) as response:
            for chunk in response.iter_bytes():
                content += chunk
                if len(content) > MAX_RESPONSE_BYTES:
                    raise httpx.DecodingError("")
                # A provider may send blanks for as long as the model works. This ends the
                # thread that nobody waits for any more.
                if time.monotonic() > ends:
                    raise httpx.ReadTimeout("")
        return response, bytes(content)

    def _read(self, response: httpx.Response, content: bytes) -> _Answer:
        answer = _Answer(status=response.status_code, headers=dict(response.headers))
        try:
            parsed = _ChatResponse.model_validate_json(content)
        except ValidationError:
            # The validation error quotes the response, so it goes no further.
            parsed = _ChatResponse()
        choice = parsed.choices[0] if parsed.choices else None
        error = parsed.error or (choice.error if choice else None)
        if error is not None:
            answer.error = error
            if response.is_success:
                # A failure after the provider began to answer comes with status 200.
                code = error.code
                answer.status = code if isinstance(code, int) else httpx.codes.BAD_GATEWAY
                # The headers belong to the 200, so they say nothing about this failure.
                answer.headers = {}
            if error.code == "json_validate_failed":
                # Groq checks the JSON itself; the caller handles it as an invalid reply.
                answer.reply = LLMReply("", parsed.model)
        elif response.is_success:
            if choice is None:
                answer.status = httpx.codes.BAD_GATEWAY
            else:
                answer.reply = LLMReply(choice.message.content or "", parsed.model)
        return answer

    def _failure(self, model: str, answer: _Answer) -> LLMRequestError:
        status = answer.status
        # Neither the message nor the body: an error may quote the posts that were sent.
        logger.warning("%s answered %s", self.label, status)
        if status == httpx.codes.UNAUTHORIZED:
            return LLMKeyRejectedError(self.label)
        # OpenRouter's 403 for a budget the user set there says which limit it is.
        if status == httpx.codes.PAYMENT_REQUIRED or (
            status == httpx.codes.FORBIDDEN and "limit_source" in (answer.error.metadata or {})
        ):
            return LLMNoCreditError(self.label)
        if status == httpx.codes.FORBIDDEN and _is_about_the_prompt(answer.error):
            return PostsRefusedError(f"A content filter of {self.label} refused the posts.")
        if status == httpx.codes.FORBIDDEN:
            return LLMRequestError(
                f"{self.label} did not allow the request. Check in your account there that your "
                "key may use this model."
            )
        if status == httpx.codes.REQUEST_ENTITY_TOO_LARGE:
            return PromptTooLongError("The posts are too long for the model.")
        # Groq answers 400 for a model it stopped offering, and 404 for one it never had.
        if status == httpx.codes.NOT_FOUND or answer.error.code == "model_decommissioned":
            return LLMRequestError(
                self.no_host_message
                or f"{self.label} does not offer this model to your account, or stopped offering "
                "it. Start a run with another model."
            )
        if status == httpx.codes.SERVICE_UNAVAILABLE and self.no_host_message:
            return LLMUnavailableError(self.no_host_message)
        # 498 is Groq's "no capacity now".
        if status >= 500 or status in (httpx.codes.REQUEST_TIMEOUT, 498):
            return LLMUnavailableError(f"{self.label} is not available now. Resume the run later.")
        is_tested = any(item.model == model and item.is_tested for item in self.recommended_models)
        if status in _UNSUPPORTED_REQUEST and not is_tested:
            return LLMRequestError(
                f"{self.label} did not accept the request for this model, so the model probably "
                "cannot chat or return JSON, which a run needs. Start a run with another model."
            )
        return LLMRequestError(f"{self.label} could not run the request.")


def _max_reply_tokens(options: Mapping[str, JsonValue]) -> int:
    """Return how many tokens the reasoning and the reply may take together."""
    for name in ("max_tokens", "max_completion_tokens"):
        limit = options.get(name)
        if isinstance(limit, int):
            return limit
    return MAX_REPLY_TOKENS


def _is_limit(answer: _Answer) -> bool:
    """Whether waiting can help: too many requests, or OpenRouter's budget for running ones."""
    source = (answer.error.metadata or {}).get("limit_source")
    return answer.status == httpx.codes.TOO_MANY_REQUESTS or (
        answer.status == httpx.codes.PAYMENT_REQUIRED and source == "openrouter_in_flight_budget"
    )


def _is_about_the_prompt(error: _Error) -> bool:
    metadata = error.metadata or {}
    return (
        not _REFUSED_PROMPT_KEYS.isdisjoint(metadata)
        or metadata.get("error_type") in _REFUSED_PROMPT_TYPES
    )


def _time_after(seconds: float) -> datetime:
    return datetime.fromtimestamp(time.time() + seconds, UTC)


def _stated_wait(headers: Mapping[str, str]) -> float | None:
    """Return the seconds the provider asks to wait, or None if it does not say."""
    retry_after = _number(headers.get("retry-after"))
    if retry_after is not None:
        return max(retry_after, 1)
    resets_at = _number(headers.get("x-ratelimit-reset"))
    if resets_at is None:
        return None
    if resets_at > _LATEST_EPOCH_SECONDS:
        resets_at /= 1000
    return max(resets_at - time.time(), 1)


def _number(value: str | None) -> float | None:
    return float(value) if value and re.fullmatch(r"\d{1,15}(\.\d+)?", value) else None
