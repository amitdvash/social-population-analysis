import logging
import time
import traceback
from datetime import UTC, datetime, timedelta

import fakeredis
import httpx
import pytest
import redis
from pydantic import SecretStr

from src.clients import redis as redis_client
from src.clients.llm import openrouter
from src.clients.llm.exceptions import (
    LLMKeyRejectedError,
    LLMQuotaUsedUpError,
    LLMRequestError,
    LLMTimeoutError,
    LLMUnavailableError,
)
from src.clients.llm.groq import GroqProvider
from src.clients.llm.ollama import OllamaProvider
from src.clients.llm.openai_compatible import OpenAICompatibleProvider
from src.clients.llm.openrouter import OpenRouterProvider
from src.clients.llm.types import LLMUsage, Quota, QuotaUnit

KEY = SecretStr("sk-secret-key-0123456789")
MODEL = "openai/gpt-oss-20b"
OTHER_MODEL = "openai/gpt-oss-120b"
FREE_MODEL = "z-ai/glm-5.3:free"
MODELS = [FREE_MODEL, OTHER_MODEL, MODEL]
FREE_REQUESTS = {"used": 13, "limit": 50, "remaining": 37}
BUDGET = {
    "scope": "key_limit",
    "limit_usd": 50,
    "remaining_usd": 17.5,
    "resets_at": "2027-01-04T00:00:00.000Z",
}
KEY_INFO: dict[str, object] = {
    "label": "sk-or-v1-au7...890",
    "is_free_tier": True,
    "free_model_daily_requests": FREE_REQUESTS,
    "effective_budget": BUDGET,
}


def openrouter_usage(answer: httpx.Response | Exception) -> LLMUsage:
    def handle(request: httpx.Request) -> httpx.Response:
        assert (request.method, str(request.url)) == ("GET", "https://openrouter.ai/api/v1/key")
        assert request.headers["authorization"] == f"Bearer {KEY.get_secret_value()}"
        if isinstance(answer, Exception):
            raise answer
        return answer

    return OpenRouterProvider(httpx.MockTransport(handle)).usage(KEY, MODELS)


def key_info(**changes: object) -> httpx.Response:
    return httpx.Response(200, json={"data": KEY_INFO | changes})


def test_openrouter_reports_the_free_requests_and_the_budget_that_blocks_first() -> None:
    before = datetime.now(UTC)
    usage = openrouter_usage(key_info())

    assert usage.is_paid is False
    [free, paid] = usage.quotas
    assert free.resets_at is not None
    assert free == Quota(
        models=("z-ai/glm-5.3:free",),
        unit=QuotaUnit.DAILY_REQUESTS,
        limit=50,
        remaining=37,
        resets_at=free.resets_at,
    )
    # The next midnight in UTC, whatever the server's own time zone is.
    assert free.resets_at.utcoffset() == timedelta(0)
    assert free.resets_at.time() == datetime.min.time()
    assert timedelta(0) < free.resets_at - before <= timedelta(days=1)
    assert paid == Quota(
        models=(OTHER_MODEL, MODEL),
        unit=QuotaUnit.USD,
        limit=50,
        remaining=17.5,
        resets_at=datetime(2027, 1, 4, tzinfo=UTC),
    )


def test_openrouter_without_a_budget_says_that_no_limit_is_set() -> None:
    usage = openrouter_usage(key_info(effective_budget=None, is_free_tier=False))

    assert usage.is_paid is True
    assert usage.quotas[1] == Quota(
        models=(OTHER_MODEL, MODEL), unit=QuotaUnit.USD, limit=None, remaining=None
    )


def test_openrouters_overspent_budget_has_nothing_left() -> None:
    usage = openrouter_usage(
        key_info(
            effective_budget=BUDGET | {"remaining_usd": -0.2, "resets_at": None},
            free_model_daily_requests=FREE_REQUESTS | {"remaining": 0},
        )
    )

    assert [quota.remaining for quota in usage.quotas] == [0, 0]
    assert usage.quotas[1].resets_at is None


@pytest.mark.parametrize(
    "changes",
    [
        {"free_model_daily_requests": None},
        {"free_model_daily_requests": {"limit": 50}},
        {"free_model_daily_requests": {"limit": "many", "remaining": 3}},
    ],
)
def test_a_part_openrouter_does_not_report_leaves_the_other_one(changes: dict[str, object]) -> None:
    [paid] = openrouter_usage(key_info(**changes)).quotas

    assert paid.unit is QuotaUnit.USD


@pytest.mark.parametrize("budget", ["none", {}, BUDGET | {"remaining_usd": None}])
def test_a_budget_in_a_new_form_is_unknown_and_not_missing(budget: object) -> None:
    [free] = openrouter_usage(key_info(effective_budget=budget)).quotas

    assert free.unit is QuotaUnit.DAILY_REQUESTS


@pytest.mark.parametrize(
    "answer",
    [
        httpx.Response(200, json={"data": {}}),
        httpx.Response(200, json={"data": None}),
        httpx.Response(200, json=[]),
        httpx.Response(200, text="<html>"),
    ],
)
def test_a_reply_without_the_numbers_is_unknown(answer: httpx.Response) -> None:
    assert openrouter_usage(answer) == LLMUsage()


@pytest.mark.parametrize(
    ("answer", "error"),
    [
        (httpx.Response(401, json={"error": {"code": 401}}), LLMKeyRejectedError),
        (httpx.Response(429), LLMUnavailableError),
        (httpx.Response(500, text=KEY.get_secret_value()), LLMUnavailableError),
        (httpx.ConnectError("refused"), LLMUnavailableError),
        (httpx.ReadTimeout("slow"), LLMTimeoutError),
    ],
)
def test_a_failure_says_what_happened_without_the_key(
    answer: httpx.Response | Exception,
    error: type[LLMRequestError],
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)

    with pytest.raises(LLMRequestError) as caught:
        openrouter_usage(answer)

    assert type(caught.value) is error
    # httpx's own errors hold the request, whose headers have the key.
    assert (caught.value.__cause__, caught.value.__context__) == (None, None)
    written = "".join(traceback.format_exception(caught.value)) + caplog.text
    assert KEY.get_secret_value() not in written


def test_a_slow_openrouter_is_given_up_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(openrouter, "USAGE_SECONDS", 0.05)

    def handle(request: httpx.Request) -> httpx.Response:
        time.sleep(0.5)
        return key_info()

    started = time.monotonic()
    with pytest.raises(LLMTimeoutError):
        OpenRouterProvider(httpx.MockTransport(handle)).usage(KEY, MODELS)
    assert time.monotonic() - started < 0.4


def groq(
    status: int = 200, provider: type[OpenAICompatibleProvider] = GroqProvider, **headers: str
) -> OpenAICompatibleProvider:
    """A provider whose every reply has these x-ratelimit headers."""
    names = {f"x-ratelimit-{name.replace('_', '-')}": value for name, value in headers.items()}
    body = {"choices": [{"message": {"content": "{}"}}]}
    return provider(
        httpx.MockTransport(
            lambda _: httpx.Response(status, json=body, headers=names | {"retry-after": "9000"})
        )
    )


def ask(provider: OpenAICompatibleProvider, model: str = MODEL, key: SecretStr = KEY) -> None:
    provider.complete(model=model, system="s", user="u", options={}, api_key=key)


REPORTED = {
    "limit_requests": "100",
    "remaining_requests": "88",
    "reset_requests": "2h52m48s",
    "limit_tokens": "8000",
    "remaining_tokens": "7000",
    "reset_tokens": "7.5s",
}


@pytest.mark.usefixtures("redis_server")
def test_groqs_last_reply_gives_the_models_daily_requests_and_when_they_were_read() -> None:
    provider = groq(**REPORTED)
    assert provider.usage(KEY, MODELS) == LLMUsage()
    before = datetime.now(UTC)

    ask(provider)

    usage = provider.usage(KEY, MODELS)
    assert usage.is_paid is False
    [quota] = usage.quotas
    assert quota.read_at is not None
    assert before <= quota.read_at <= datetime.now(UTC)
    assert quota == Quota(
        models=(MODEL,),
        unit=QuotaUnit.DAILY_REQUESTS,
        limit=100,
        remaining=88,
        resets_at=quota.read_at + timedelta(hours=2, minutes=52, seconds=48),
        read_at=quota.read_at,
    )
    # Another key has its own account.
    assert provider.usage(SecretStr("gsk-another-key"), MODELS) == LLMUsage()


@pytest.mark.usefixtures("redis_server")
def test_groq_counts_each_model_alone_and_the_newest_reply_replaces_the_last() -> None:
    ask(groq(**REPORTED))
    ask(groq(**REPORTED | {"remaining_requests": "87"}))
    ask(groq(**REPORTED | {"remaining_requests": "3", "limit_tokens": "300000"}), OTHER_MODEL)

    usage = groq().usage(KEY, MODELS)

    assert {quota.models: quota.remaining for quota in usage.quotas} == {
        (MODEL,): 87,
        (OTHER_MODEL,): 3,
    }
    # The last reply reported more tokens a minute than the free plan has.
    assert usage.is_paid is True


@pytest.mark.usefixtures("redis_server")
def test_a_reply_that_refuses_the_request_reports_the_usage_too() -> None:
    provider = groq(status=429, **REPORTED | {"remaining_requests": "0"})

    with pytest.raises(LLMQuotaUsedUpError):
        ask(provider)

    [quota] = provider.usage(KEY, MODELS).quotas
    assert quota.remaining == 0


def test_groqs_number_is_dropped_once_its_reset_time_passed(
    redis_server: fakeredis.FakeServer,
) -> None:
    ask(groq(**REPORTED | {"reset_requests": "200ms"}))
    assert len(groq().usage(KEY, MODELS).quotas) == 1

    time.sleep(1.1)

    assert groq().usage(KEY, MODELS) == LLMUsage()


@pytest.mark.usefixtures("redis_server")
@pytest.mark.parametrize(
    "changes",
    [
        {"remaining_requests": ""},
        {"remaining_requests": "-1"},
        {"limit_requests": "unlimited"},
        {"reset_requests": ""},
        {"reset_requests": "soon"},
        {"reset_requests": "0s"},
    ],
)
def test_groqs_numbers_are_unknown_when_one_is_missing_or_malformed(
    changes: dict[str, str],
) -> None:
    provider = groq(**REPORTED | changes)

    ask(provider)

    assert provider.usage(KEY, MODELS) == LLMUsage()


@pytest.mark.usefixtures("redis_server")
def test_without_the_header_of_the_plan_it_is_unknown_if_the_account_pays() -> None:
    provider = groq(**REPORTED | {"limit_tokens": ""})

    ask(provider)

    usage = provider.usage(KEY, MODELS)
    assert (len(usage.quotas), usage.is_paid) == (1, None)


@pytest.mark.parametrize(
    ("text", "seconds"),
    [("2m59.56s", 179.56), ("1h0m3s", 3603), ("7.66s", 7.66), ("120ms", 0.12), ("14m24s", 864)],
)
def test_the_reset_time_is_read_in_every_form(
    redis_server: fakeredis.FakeServer, text: str, seconds: float
) -> None:
    provider = groq(**REPORTED | {"reset_requests": text})

    ask(provider)

    [quota] = provider.usage(KEY, MODELS).quotas
    assert quota.resets_at is not None
    assert quota.read_at is not None
    assert (quota.resets_at - quota.read_at).total_seconds() == pytest.approx(seconds)


def test_the_saved_usage_holds_no_key(redis_server: fakeredis.FakeServer) -> None:
    ask(groq(**REPORTED))

    saved = fakeredis.FakeRedis(server=redis_server)
    names = saved.keys("*:usage:*")
    assert len(names) == 1
    assert 0 < saved.ttl(names[0]) <= 10_368
    assert KEY.get_secret_value() not in f"{names}{saved.get(names[0])}"


class BrokenRedis(fakeredis.FakeRedis):
    """Fails only to save and to read the usage."""

    def set(self, *args: object, **kwargs: object) -> None:
        raise redis.exceptions.ConnectionError("refused")

    def mget(self, *args: object, **kwargs: object) -> None:
        raise redis.exceptions.TimeoutError("slow")


def test_usage_that_cannot_be_saved_does_not_fail_the_run(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setattr(redis_client, "get_redis", BrokenRedis)

    ask(groq(**REPORTED))

    assert "usage was not saved: ConnectionError" in caplog.text
    with pytest.raises(LLMUnavailableError):
        groq().usage(KEY, MODELS)


@pytest.mark.usefixtures("redis_server")
def test_a_provider_that_reports_nothing_needs_no_code_and_is_unknown() -> None:
    class Third(OpenAICompatibleProvider):
        label = "Third"
        base_url = "https://third.example/v1"

    third = groq(provider=Third, **REPORTED)
    ask(third)

    # Its headers may count the requests of a minute, so they are not taken for the day's.
    assert third.usage(KEY, MODELS) == LLMUsage()
    assert OllamaProvider().usage(KEY, MODELS) == LLMUsage()
