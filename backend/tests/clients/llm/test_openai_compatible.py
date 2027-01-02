import json
import logging
import socketserver
import threading
import time
import traceback
from collections.abc import Callable, Iterator
from string import ascii_letters

import httpx
import pyarrow as pa
import pytest
from pydantic import JsonValue, SecretStr
from redis.exceptions import ConnectionError as RedisConnectionError

from src.clients import redis as redis_client
from src.clients.llm import openai_compatible, openrouter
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
from src.clients.llm.groq import FREE_PLAN, GroqProvider
from src.clients.llm.openai_compatible import (
    BYTES_PER_TOKEN,
    LONG_PROMPT_BYTES,
    MAX_CALL_SECONDS,
    MAX_REPLY_TOKENS,
    MAX_WAIT,
    REQUEST_SECONDS,
    OpenAICompatibleProvider,
)
from src.clients.llm.openrouter import OpenRouterProvider
from src.clients.llm.rate_limit import WINDOW, KeyRateLimiter
from src.clients.llm.types import LLMReply, ReasoningLevel
from src.config import settings
from src.questionnaires.processor import (
    MAX_FAILED_REPLIES,
    RETRY_DELAYS,
    build_system_prompt,
    build_user_prompt,
)
from src.questionnaires.schemas import TEXT_LIMITS, TextSize
from src.questionnaires.service import list_questionnaires, longest_prompt_tokens
from src.questionnaires.types import Post
from src.shared.pipeline import run_pipeline
from src.shared.types import Batch, BatchResult
from tests.clients.llm.helpers import with_models
from tests.shared.conftest import InMemoryResultStore

pytestmark = pytest.mark.usefixtures("redis_server")

KEY = "sk-secret-key-0123456789"
NOW = 1_800_000_000.0
MAX_POSTS_BYTES = TEXT_LIMITS[TextSize.STANDARD].max_posts_bytes
PROVIDERS = [OpenRouterProvider, GroqProvider]
Provider = type[OpenAICompatibleProvider]


class Clock:
    """Stands in for the time module: sleeping only moves it forward."""

    def __init__(self) -> None:
        self.now = NOW
        self.sleeps: list[float] = []

    def time(self) -> float:
        return self.now

    def monotonic(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds
        if seconds:
            self.sleeps.append(seconds)


@pytest.fixture(autouse=True)
def clock(monkeypatch: pytest.MonkeyPatch) -> Clock:
    clock = Clock()
    monkeypatch.setattr(openai_compatible, "time", clock)
    return clock


def success(text: str | None = '{"1": "NA"}', **headers: str) -> httpx.Response:
    choice = {"message": {"role": "assistant", "content": text}, "finish_reason": "stop"}
    body = {"model": "openai/gpt-oss-20b-2508", "choices": [choice]}
    return httpx.Response(200, json=body, headers=headers)


def failure(status: int, headers: dict[str, str] | None = None, **error: object) -> httpx.Response:
    # The message quotes the prompt, as a real one may.
    body = {"error": {"message": f"Bad: the posts {KEY}", **error}}
    return httpx.Response(status, json=body, headers=headers)


class Server:
    """Answers with each response in turn, and repeats the last one."""

    def __init__(self, *answers: httpx.Response | Exception) -> None:
        self._answers = list(answers)
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        answer = self._answers.pop(0) if len(self._answers) > 1 else self._answers[0]
        if isinstance(answer, Exception):
            raise answer
        return httpx.Response(answer.status_code, headers=answer.headers, content=answer.content)


def complete(
    provider: Provider, server: Callable[[httpx.Request], httpx.Response], user: str = "the posts"
) -> LLMReply:
    model = "openai/gpt-oss-20b"
    asked = provider(with_models(server))
    return asked.complete(
        model=model,
        system="instructions",
        user=user,
        options=asked.request_options(model),
        api_key=SecretStr(KEY),
    )


@pytest.mark.parametrize(
    ("provider", "url", "options"),
    [
        (
            OpenRouterProvider,
            "https://openrouter.ai/api/v1/chat/completions",
            {
                "max_tokens": openrouter.MAX_REPLY_TOKENS,
                "reasoning": {"effort": "low", "exclude": True},
                "provider": {"require_parameters": True},
                "plugins": [{"id": "web", "enabled": False}],
            },
        ),
        (
            GroqProvider,
            "https://api.groq.com/openai/v1/chat/completions",
            {
                "max_completion_tokens": MAX_REPLY_TOKENS,
                "reasoning_effort": "low",
                "include_reasoning": False,
            },
        ),
    ],
)
def test_a_completion_sends_the_prompt_with_the_users_key(
    provider: Provider, url: str, options: dict[str, object]
) -> None:
    server = Server(success())

    reply = complete(provider, server)

    assert reply == ('{"1": "NA"}', "openai/gpt-oss-20b-2508")
    [request] = server.requests
    assert str(request.url) == url
    assert request.headers["authorization"] == f"Bearer {KEY}"
    # The whole body: no tools, which a post could make the model use.
    assert json.loads(request.content) == {
        "model": "openai/gpt-oss-20b",
        "messages": [
            {"role": "system", "content": "instructions"},
            {"role": "user", "content": "the posts"},
        ],
        "temperature": 0,
        "response_format": {"type": "json_object"},
        **options,
    }


def test_another_provider_needs_only_an_address_and_a_label() -> None:
    class Third(OpenAICompatibleProvider):
        label = "Third"
        base_url = "https://third.example/v1"

    server = Server(success())

    assert complete(Third, server).text == '{"1": "NA"}'
    assert str(server.requests[0].url) == "https://third.example/v1/chat/completions"


@pytest.mark.parametrize("provider", PROVIDERS)
def test_without_a_key_nothing_is_sent(provider: Provider) -> None:
    server = Server(success())

    with pytest.raises(LLMKeyMissingError, match="Settings > LLM account"):
        provider(with_models(server)).complete(model="m", system="s", user="u", options={})

    assert server.requests == []


@pytest.mark.parametrize("provider", PROVIDERS)
@pytest.mark.parametrize(
    ("answer", "error", "message"),
    [
        (failure(401), LLMKeyRejectedError, "rejected your API key"),
        (failure(402), LLMNoCreditError, "no credit left"),
        (
            failure(402, metadata={"limit_source": "openrouter_credits"}),
            LLMNoCreditError,
            "no credit left",
        ),
        (
            failure(402, metadata={"limit_source": "openrouter_key_limit"}),
            LLMNoCreditError,
            "no credit left",
        ),
        (failure(403), LLMRequestError, "did not allow"),
        (
            failure(403, metadata={"error_type": "permission_denied"}),
            LLMRequestError,
            "did not allow",
        ),
        (
            failure(403, metadata={"limit_source": "openrouter_workspace_budget"}),
            LLMNoCreditError,
            "no credit left",
        ),
        (
            failure(403, metadata={"reasons": ["self-harm"], "flagged_input": "the posts"}),
            PostsRefusedError,
            "refused the posts",
        ),
        (
            failure(403, metadata={"patterns": ["the posts"]}),
            PostsRefusedError,
            "refused the posts",
        ),
        (
            failure(200, code=403, metadata={"error_type": "content_policy_violation"}),
            PostsRefusedError,
            "refused the posts",
        ),
        (failure(413), PromptTooLongError, "too long"),
        (failure(400), LLMRequestError, "could not run"),
        (failure(500), LLMUnavailableError, "not available now"),
        (failure(498), LLMUnavailableError, "not available now"),
        (httpx.Response(502, text="<html>"), LLMUnavailableError, "not available now"),
        (httpx.Response(200, text="not JSON"), LLMUnavailableError, "not available now"),
        (httpx.Response(200, json={"choices": []}), LLMUnavailableError, "not available now"),
        # Failures after the provider began to answer come with status 200.
        (failure(200, code=401), LLMKeyRejectedError, "rejected your API key"),
        (failure(200, code=402), LLMNoCreditError, "no credit left"),
        (failure(200, code="server_error"), LLMUnavailableError, "not available now"),
        (
            httpx.Response(
                200,
                json={"choices": [{"message": {"content": "{"}, "error": {"code": 502}}]},
            ),
            LLMUnavailableError,
            "not available now",
        ),
        (httpx.ConnectError("refused"), LLMUnavailableError, "could not be reached"),
        (httpx.ConnectTimeout("slow"), LLMUnavailableError, "could not be reached"),
        (httpx.ReadTimeout("slow"), LLMTimeoutError, "too long to answer"),
    ],
)
def test_a_failure_that_waiting_cannot_fix_is_not_retried(
    provider: Provider,
    clock: Clock,
    answer: httpx.Response | Exception,
    error: type[LLMRequestError],
    message: str,
) -> None:
    server = Server(answer)

    with pytest.raises(LLMRequestError, match=message) as caught:
        complete(provider, server)

    assert type(caught.value) is error
    assert (len(server.requests), clock.sleeps) == (1, [])


@pytest.mark.parametrize(("status", "error"), [(404, LLMRequestError), (503, LLMUnavailableError)])
def test_openrouter_says_when_no_company_can_run_the_model(
    status: int, error: type[LLMRequestError]
) -> None:
    with pytest.raises(error, match="No company that OpenRouter works with can run this model"):
        complete(OpenRouterProvider, Server(failure(status)))


@pytest.mark.parametrize("provider", PROVIDERS)
@pytest.mark.parametrize(
    "answer",
    [
        failure(401),
        failure(429, {"retry-after": "9000"}),
        failure(403, metadata={"reasons": [KEY], "flagged_input": f"the posts {KEY}"}),
        failure(500),
        httpx.Response(200, text=f"not JSON {KEY}"),
        httpx.ConnectError("refused"),
        httpx.ReadTimeout("slow"),
    ],
)
def test_no_error_or_log_holds_the_key_or_the_posts(
    provider: Provider, answer: httpx.Response | Exception, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)

    with pytest.raises(LLMRequestError) as caught:
        complete(provider, Server(answer))

    error = caught.value
    # httpx's own errors hold the request, whose headers have the key.
    assert (error.__cause__, error.__context__) == (None, None)
    written = "".join(traceback.format_exception(error)) + repr(vars(error)) + caplog.text
    assert KEY not in written
    for own_words in ("the posts or routinely", "refused the posts"):
        written = written.replace(own_words, "")
    assert "the posts" not in written


@pytest.mark.parametrize("provider", PROVIDERS)
@pytest.mark.parametrize(
    ("headers", "wait"),
    [
        ({"retry-after": "20"}, 20),
        ({"retry-after": "7.5"}, 7.5),
        ({"x-ratelimit-reset": str(int((NOW + 30) * 1000))}, 30),
        ({"x-ratelimit-reset": str(int(NOW + 30))}, 30),
        ({"retry-after": "Wed, 21 Oct 2026 07:28:00 GMT"}, 5),
        ({}, 5),
    ],
)
def test_a_short_limit_is_waited_out(
    provider: Provider, clock: Clock, headers: dict[str, str], wait: float
) -> None:
    server = Server(failure(429, headers), success())

    assert complete(provider, server).text == '{"1": "NA"}'

    assert clock.sleeps == [pytest.approx(wait)]


def test_openrouters_budget_for_running_requests_is_a_short_limit(clock: Clock) -> None:
    metadata = {
        "limit_source": "openrouter_in_flight_budget",
        "reason": "in_flight_budget_exhausted",
    }
    server = Server(failure(402, {"retry-after": "3"}, metadata=metadata), success())

    complete(OpenRouterProvider, server)

    assert clock.sleeps == [3]


def test_a_limit_inside_a_successful_answer_is_waited_out(clock: Clock) -> None:
    complete(OpenRouterProvider, Server(failure(200, code=429), success()))

    assert clock.sleeps == [5]


@pytest.mark.parametrize(
    ("provider", "headers"),
    [
        (OpenRouterProvider, {"x-ratelimit-reset": str(int((NOW + 864) * 1000))}),
        (GroqProvider, {"retry-after": "864"}),
    ],
)
def test_a_limit_with_a_long_wait_is_a_used_up_quota(
    provider: Provider, headers: dict[str, str], clock: Clock
) -> None:
    server = Server(failure(429, headers))

    with pytest.raises(LLMQuotaUsedUpError, match=r"after 15 Jan 2027, 08:14 UTC"):
        complete(provider, server)

    assert (len(server.requests), clock.sleeps) == (1, [])


@pytest.mark.parametrize(
    ("provider", "sleeps", "error"),
    [
        (OpenRouterProvider, [5, 10, 20, 40], LLMModelBusyError),
        # Three of its requests fill a free minute, so the fourth waits for the next one.
        (GroqProvider, [5, 10, WINDOW - 15, 40], LLMRequestError),
    ],
)
def test_a_limit_without_a_time_that_does_not_end_may_be_a_busy_model(
    provider: Provider, clock: Clock, sleeps: list[float], error: type[LLMRequestError]
) -> None:
    server = Server(failure(429))

    with pytest.raises(LLMRequestError, match="busy") as raised:
        complete(provider, server)

    # Neither says that the quota is used up, nor makes the questionnaire ask again.
    assert type(raised.value) is error

    assert clock.sleeps == pytest.approx(sleeps)
    assert sum(clock.sleeps) <= MAX_WAIT


def test_a_limit_of_one_run_also_holds_back_the_others_on_the_key(clock: Clock) -> None:
    waited: list[float] = []

    def limited_once(request: httpx.Request) -> httpx.Response:
        if not waited:
            waited.append(0)
            return failure(429, {"retry-after": "30"})
        return success()

    original_sleep = clock.sleep

    def sleep(seconds: float) -> None:
        if seconds == 30:
            # Another run sends its next request while this one waits.
            clock.sleep = original_sleep  # type: ignore[method-assign]
            before = clock.now
            complete(GroqProvider, Server(success()))
            waited.append(clock.now - before)
            return
        original_sleep(seconds)

    clock.sleep = sleep  # type: ignore[method-assign]

    complete(GroqProvider, limited_once)

    assert waited == [0, 30]


def test_a_retry_takes_a_new_place_behind_the_other_runs(clock: Clock) -> None:
    # Each prompt fills a free minute, so only one request may leave in each.
    long = "x" * 5_000 * BYTES_PER_TOKEN
    server = Server(failure(429, {"retry-after": "2"}), success())

    complete(GroqProvider, server, long)

    # Not after 2 seconds: the refused request may count, so the retry waits for its own minute.
    assert clock.sleeps == [pytest.approx(WINDOW)]


def test_a_retry_whose_new_place_is_too_far_is_a_used_up_quota(clock: Clock) -> None:
    long = "x" * 5_000 * BYTES_PER_TOKEN
    complete(GroqProvider, Server(success()), long)
    server = Server(failure(429, {"retry-after": "2"}))

    with pytest.raises(LLMQuotaUsedUpError):
        complete(GroqProvider, server, long)

    # The place after the first request, then one more.
    assert clock.sleeps == [pytest.approx(WINDOW)] * 2
    assert len(server.requests) == 2


def test_groqs_free_limit_is_kept_until_it_reports_a_paid_plan(clock: Clock) -> None:
    free = Server(success(**{"x-ratelimit-limit-tokens": "8000"}))
    for _ in range(4):
        complete(GroqProvider, free)
    # Two requests of 2,048 tokens and more in one minute, then the third waits.
    assert len(clock.sleeps) == 1

    clock.sleeps.clear()
    clock.now += 600
    paid = Server(success(**{"x-ratelimit-limit-tokens": "250000"}))
    for _ in range(20):
        complete(GroqProvider, paid)
    assert clock.sleeps == []


def test_a_reply_that_trickles_in_does_not_outlast_the_time_of_a_call(clock: Clock) -> None:
    sent: list[bytes] = []

    class Trickle(httpx.SyncByteStream):
        def __iter__(self) -> Iterator[bytes]:
            while True:
                clock.now += 10
                sent.append(b" ")
                yield b" "

    with pytest.raises(LLMTimeoutError):
        complete(OpenRouterProvider, lambda _: httpx.Response(200, stream=Trickle()))

    assert clock.now - NOW <= MAX_CALL_SECONDS
    assert len(sent) == 7


@pytest.mark.parametrize(
    ("reasoning", "prompt_bytes", "seconds"),
    [
        (None, MAX_POSTS_BYTES, REQUEST_SECONDS),
        (ReasoningLevel.LOW, MAX_POSTS_BYTES, REQUEST_SECONDS),
        (ReasoningLevel.MEDIUM, MAX_POSTS_BYTES, MAX_CALL_SECONDS),
        (ReasoningLevel.HIGH, MAX_POSTS_BYTES, MAX_CALL_SECONDS),
        (None, TEXT_LIMITS[TextSize.LONG].max_posts_bytes, MAX_CALL_SECONDS),
    ],
)
def test_more_reasoning_and_long_text_get_more_time(
    reasoning: ReasoningLevel | None, prompt_bytes: int, seconds: float
) -> None:
    server = Server(success())
    provider = OpenRouterProvider(with_models(server))
    model = "openai/gpt-oss-20b"

    provider.complete(
        model=model,
        system="instructions",
        user="x" * prompt_bytes,
        options=provider.request_options(model, reasoning),
        api_key=SecretStr(KEY),
    )

    assert server.requests[0].extensions["timeout"]["read"] == seconds


def test_the_longest_prompt_of_a_run_with_standard_text_is_not_a_long_one() -> None:
    assert (longest_prompt_tokens() + 1) * BYTES_PER_TOKEN < LONG_PROMPT_BYTES


@pytest.mark.parametrize(
    ("options", "tokens"),
    [({"max_tokens": 8192}, 8192), ({"max_completion_tokens": 2048}, 2048), ({}, MAX_REPLY_TOKENS)],
)
def test_the_place_in_the_minute_is_for_the_reply_the_request_allows(
    monkeypatch: pytest.MonkeyPatch, options: dict[str, JsonValue], tokens: int
) -> None:
    reserved: list[int] = []

    def reserve(_: KeyRateLimiter, now: float, tokens: int, max_wait: float) -> float:
        reserved.append(tokens)
        return 0

    monkeypatch.setattr(KeyRateLimiter, "reserve", reserve)
    provider = GroqProvider(httpx.MockTransport(Server(success())))

    provider.complete(model="m", system="", user="x" * 300, options=options, api_key=SecretStr(KEY))

    assert reserved == [300 // BYTES_PER_TOKEN + tokens]


@pytest.mark.parametrize(
    "parts",
    [
        # The headers and one byte arrive late, then nothing.
        [b"HTTP/1.1 200 OK\r\nContent-Length: 9\r\n\r\n", b" "],
        # The headers themselves never end.
        [b"HTTP/1.1 200 OK\r\n", *[b"X-Wait: 1\r\n"] * 20],
    ],
)
def test_a_call_ends_on_time_however_the_provider_stalls(
    monkeypatch: pytest.MonkeyPatch, parts: list[bytes]
) -> None:
    limit = 0.5
    monkeypatch.setattr(openai_compatible, "time", time)
    monkeypatch.setattr(openai_compatible, "REQUEST_SECONDS", limit)
    is_over = threading.Event()

    class Stall(socketserver.BaseRequestHandler):
        def handle(self) -> None:
            self.request.recv(65536)
            for part in parts:
                if is_over.wait(limit * 0.8):
                    return
                self.request.sendall(part)
            is_over.wait()

    with socketserver.ThreadingTCPServer(("127.0.0.1", 0), Stall) as server:
        threading.Thread(target=server.serve_forever).start()

        class Stalling(OpenAICompatibleProvider):
            label = "Stalling"
            base_url = f"http://127.0.0.1:{server.server_address[1]}"

        started = time.monotonic()
        try:
            with pytest.raises(LLMTimeoutError):
                Stalling().complete(
                    model="m", system="s", user="u", options={}, api_key=SecretStr(KEY)
                )
            seconds = time.monotonic() - started
        finally:
            is_over.set()
            server.shutdown()

    assert seconds < limit * 1.5


def test_a_batch_ends_within_ten_minutes_even_when_every_call_is_slow() -> None:
    # An outage after the last delay ends the run, so the most calls are one per delay and one
    # per late reply.
    calls = len(RETRY_DELAYS) + MAX_FAILED_REPLIES

    assert calls * MAX_CALL_SECONDS + sum(RETRY_DELAYS) < 600


@pytest.mark.parametrize(
    "answer",
    [
        failure(400, code="json_validate_failed", failed_generation="the posts"),
        success(None),
    ],
)
def test_a_reply_that_is_not_json_goes_back_as_an_empty_one(answer: httpx.Response) -> None:
    assert complete(GroqProvider, Server(answer)).text == ""


@pytest.mark.parametrize("provider", PROVIDERS)
def test_an_outside_model_may_answer_differently_the_next_time(provider: Provider) -> None:
    assert not provider(with_models(Server(success()))).repeats_replies


def test_the_longest_prompt_and_its_reply_fit_in_groqs_free_minute() -> None:
    questionnaire = max(list_questionnaires(), key=lambda item: len(item.items))
    text = (ascii_letters * MAX_POSTS_BYTES)[:MAX_POSTS_BYTES]
    system = build_system_prompt(questionnaire)
    user = build_user_prompt([Post("p1", text)], questionnaire)

    prompt_tokens = len((system + user).encode()) / BYTES_PER_TOKEN

    assert FREE_PLAN.tokens_per_minute is not None
    assert prompt_tokens + MAX_REPLY_TOKENS < FREE_PLAN.tokens_per_minute


def test_only_openrouters_free_model_is_held_to_its_requests_a_minute(clock: Clock) -> None:
    server = Server(success())
    provider = OpenRouterProvider(with_models(server))

    def ask(model: str) -> None:
        for _ in range(21):
            provider.complete(model=model, system="", user="", options={}, api_key=SecretStr(KEY))

    ask("openai/gpt-oss-20b")
    assert clock.sleeps == []
    ask("z-ai/glm-5.3:free")
    assert clock.sleeps == [WINDOW]
    sent = json.loads(server.requests[-1].content)
    assert sent["model"] == "z-ai/glm-5.3:free"


@pytest.mark.parametrize(
    ("seconds", "when"), [("5", "in a few minutes"), ("864", "after 15 Jan 2027, 08:14 UTC")]
)
def test_openrouters_busy_company_is_not_a_used_up_quota(seconds: str, when: str) -> None:
    server = Server(failure(429, {"retry-after": seconds}))

    with pytest.raises(LLMModelBusyError, match=f"not your account's limit.* {when}"):
        complete(OpenRouterProvider, server)

    # Not one every 5 seconds for two minutes: each may count against the daily limit.
    assert len(server.requests) <= 5


def test_a_busy_company_does_not_hold_back_the_keys_other_models(clock: Clock) -> None:
    with pytest.raises(LLMModelBusyError):
        complete(OpenRouterProvider, Server(failure(429)))
    clock.sleeps.clear()
    clock.now = NOW + 1

    complete(OpenRouterProvider, Server(success()))

    assert clock.sleeps == []


def test_an_organizations_own_limit_at_openrouter_is_not_a_busy_company() -> None:
    limit = {"limit_source": "openrouter_guardrail_rate_limit"}

    with pytest.raises(LLMQuotaUsedUpError):
        complete(OpenRouterProvider, Server(failure(429, {"retry-after": "864"}, metadata=limit)))


def test_openrouters_daily_free_limit_stops_the_run_and_says_when_it_ends(clock: Clock) -> None:
    resets_at = str(int((NOW + 3 * 3600) * 1000))
    server = Server(failure(429, {"x-ratelimit-remaining": "0", "x-ratelimit-reset": resets_at}))
    provider = OpenRouterProvider(with_models(server))

    with pytest.raises(LLMQuotaUsedUpError, match="Resume the run after 15 Jan 2027, 11:00 UTC"):
        provider.complete(
            model="z-ai/glm-5.3:free", system="", user="", options={}, api_key=SecretStr(KEY)
        )
    assert len(server.requests) == 1


def parallel_requests(provider: OpenAICompatibleProvider, model: str) -> int:
    return provider.parallel_requests(model, SecretStr(KEY))


def test_only_a_free_plan_keeps_a_run_at_one_request_at_a_time(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "llm_parallel_requests", 5)

    assert parallel_requests(OpenRouterProvider(), "openai/gpt-oss-20b") == 5
    assert parallel_requests(OpenRouterProvider(), "z-ai/glm-5.3:free") == 1
    assert parallel_requests(GroqProvider(), "openai/gpt-oss-20b") == 1


def test_an_unreadable_plan_does_not_end_the_run_before_its_replies_are_saved(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail() -> None:
        raise RedisConnectionError

    monkeypatch.setattr(redis_client, "get_redis", fail)

    assert parallel_requests(GroqProvider(), "openai/gpt-oss-20b") == 1


def run_through(
    provider: OpenAICompatibleProvider, count: int, user: str = "the posts"
) -> InMemoryResultStore:
    """Send one request per batch, through the pipeline, as a questionnaire run does."""
    model = "openai/gpt-oss-20b"

    def process(batch: Batch) -> BatchResult:
        provider.complete(model=model, system="", user=user, options={}, api_key=SecretStr(KEY))
        return BatchResult(index=batch.index, table=batch.table)

    store = InMemoryResultStore()
    batches = [Batch(index=index, table=pa.table({"post_seq": [index]})) for index in range(count)]
    run_pipeline(batches, process, store, max_in_flight=lambda: parallel_requests(provider, model))
    return store


def test_a_run_on_a_free_plan_does_not_stop_on_a_quota_that_is_not_used_up(clock: Clock) -> None:
    # Each request fills a free minute: with 8 at once, the fourth would wait over MAX_WAIT.
    long = "x" * 5_000 * BYTES_PER_TOKEN
    server = Server(success(**{"x-ratelimit-limit-tokens": "8000"}))

    store = run_through(GroqProvider(with_models(server)), 8, long)

    assert len(store.saved) == len(server.requests) == 8
    assert clock.sleeps == [pytest.approx(WINDOW)] * 7


def test_a_run_on_a_paid_plan_rises_to_the_setting_after_its_first_reply(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "llm_parallel_requests", 3)
    lock = threading.Lock()
    # Passes only if three requests are at the provider at the same time.
    together = threading.Barrier(3)
    arrived = 0
    replied = 0
    in_flight: list[int] = []

    def answer(_: httpx.Request) -> httpx.Response:
        nonlocal arrived, replied
        with lock:
            arrived += 1
            is_first = arrived == 1
            in_flight.append(arrived - replied)
        if not is_first:
            together.wait(timeout=10)
        with lock:
            replied += 1
        return success(**{"x-ratelimit-limit-tokens": "250000"})

    store = run_through(GroqProvider(with_models(answer)), 7)

    assert len(store.saved) == 7
    # The second request came only after the first reply.
    assert in_flight[:2] == [1, 1]
    assert max(in_flight) == 3
