"""Which companies behind OpenRouter may get posts, from its live list (#261)."""

import json
import threading
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import httpx
import pytest
from pydantic import SecretStr

from src.clients.llm import openrouter_privacy
from src.clients.llm.exceptions import LLMRequestError, LLMUnavailableError
from src.clients.llm.openrouter import OpenRouterProvider
from src.clients.llm.openrouter_privacy import (
    MAX_AGE,
    REFRESH_AFTER,
    RETRY_AFTER,
    PrivateEndpoints,
)
from src.clients.llm.types import LLMReply
from tests.clients.llm.helpers import endpoint

pytestmark = pytest.mark.usefixtures("redis_server")

MODEL = "openai/gpt-oss-20b"
RULES = {"data_collection": "deny", "zdr": True, "require_parameters": True}


class OpenRouter:
    """Answers with its list as it is now, and records the posts it was sent."""

    def __init__(self, *endpoints: Any) -> None:
        self.list: httpx.Response | Exception = httpx.Response(200, json={"data": endpoints})
        self.lists_read = 0
        self.completions: list[dict[str, Any]] = []
        self.provider = OpenRouterProvider(httpx.MockTransport(self._answer))

    def publish(self, *endpoints: Any) -> None:
        self.list = httpx.Response(200, json={"data": endpoints})

    def ask(self, model: str = MODEL) -> LLMReply:
        return self.provider.complete(
            model=model, system="s", user="u", options={}, api_key=SecretStr("sk-key")
        )

    def _answer(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v1/endpoints/zdr":
            self.lists_read += 1
            if isinstance(self.list, Exception):
                raise self.list
            return httpx.Response(self.list.status_code, content=self.list.content)
        self.completions.append(json.loads(request.content))
        return httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}]})


class Clock:
    now = 5_000.0

    def monotonic(self) -> float:
        return self.now


@pytest.fixture(autouse=True)
def clock(monkeypatch: pytest.MonkeyPatch) -> Clock:
    clock = Clock()
    monkeypatch.setattr(openrouter_privacy, "time", clock)
    return clock


def test_only_companies_whose_every_offer_of_the_model_keeps_nothing_get_posts() -> None:
    openrouter = OpenRouter(
        endpoint(MODEL, "good/fp8"),
        endpoint(MODEL, "good/fp8/fast"),
        endpoint(MODEL, "keeps", safety_retention=True),
        # A request names a company and not one of its offers.
        endpoint(MODEL, "mixed/eu"),
        endpoint(MODEL, "mixed/us", safety_retention=True),
        # What it does with another model does not count.
        endpoint(MODEL, "varied"),
        endpoint("other/model", "varied", safety_retention=True),
        endpoint("other/model", "elsewhere"),
    )

    openrouter.ask()

    assert openrouter.completions[0]["provider"] == {**RULES, "only": ["good", "varied"]}


@pytest.mark.parametrize("flag", [None, 0, "false", "", [], {}])
def test_a_flag_that_is_not_exactly_false_counts_as_keeping_posts(flag: object) -> None:
    unclear = endpoint(MODEL, "unclear", safety_retention=flag)
    silent = endpoint(MODEL, "silent")
    del silent["safety_retention"]
    openrouter = OpenRouter(unclear, silent, endpoint(MODEL, "good"))

    openrouter.ask()

    assert openrouter.completions[0]["provider"]["only"] == ["good"]


@pytest.mark.parametrize(
    "endpoints",
    [
        [endpoint(MODEL, "keeps", safety_retention=True)],
        # Not a name that a request could hold a company to.
        [endpoint(MODEL, "")],
        [endpoint(MODEL, "a company, *")],
        # The provider stopped offering the model.
        [endpoint("other/model", "good")],
    ],
)
def test_a_model_that_no_company_may_run_is_never_asked(endpoints: list[object]) -> None:
    openrouter = OpenRouter(*endpoints)

    for ask in (openrouter.ask, lambda: openrouter.provider.request_options(MODEL)):
        with pytest.raises(LLMRequestError, match="No company .* stopped offering the model"):
            ask()

    assert openrouter.completions == []


@pytest.mark.parametrize(
    "unreadable",
    [
        httpx.Response(500),
        httpx.Response(401),
        httpx.Response(200, text="<html>"),
        httpx.Response(200, json={"data": []}),
        httpx.Response(200, json={"data": None}),
        # An offer without its company may be the one that keeps posts.
        httpx.Response(200, json={"data": [endpoint(MODEL, "good"), {"model_id": MODEL}]}),
        httpx.Response(200, json={"data": [endpoint(MODEL, "good"), {"tag": "keeps"}]}),
        httpx.ConnectError("refused"),
        httpx.ReadTimeout("slow"),
    ],
)
def test_without_the_list_no_post_is_sent(unreadable: httpx.Response | Exception) -> None:
    openrouter = OpenRouter()
    openrouter.list = unreadable

    with pytest.raises(LLMRequestError, match="no posts were sent") as caught:
        openrouter.ask()

    # Not a timeout, which would only skip the author.
    assert type(caught.value) is LLMUnavailableError
    assert openrouter.completions == []


def test_a_long_run_sees_a_company_that_starts_to_keep_posts(clock: Clock) -> None:
    openrouter = OpenRouter(endpoint(MODEL, "good"), endpoint(MODEL, "changes"))
    openrouter.ask()
    openrouter.publish(endpoint(MODEL, "good"), endpoint(MODEL, "changes", safety_retention=True))

    clock.now += REFRESH_AFTER - 1
    openrouter.ask()
    clock.now += 1
    openrouter.ask()

    allowed = [body["provider"]["only"] for body in openrouter.completions]
    assert allowed == [["changes", "good"], ["changes", "good"], ["good"]]
    assert openrouter.lists_read == 2


def test_a_recent_copy_is_used_during_an_outage_but_not_an_old_one(clock: Clock) -> None:
    openrouter = OpenRouter(endpoint(MODEL, "good"))
    openrouter.ask()
    openrouter.list = httpx.Response(503)

    clock.now += MAX_AGE - 1
    openrouter.ask()
    clock.now += 1
    with pytest.raises(LLMUnavailableError):
        openrouter.ask()
    assert len(openrouter.completions) == 2
    # The requests in flight do not each wait for another try.
    assert openrouter.lists_read == 2

    openrouter.publish(endpoint(MODEL, "good"))
    clock.now += RETRY_AFTER
    openrouter.ask()
    assert len(openrouter.completions) == 3


def test_a_runs_stored_options_cannot_widen_who_gets_posts() -> None:
    openrouter = OpenRouter(endpoint(MODEL, "good"))
    # As a run from before the live list stored them.
    stored = {
        "temperature": 0,
        "provider": {"zdr": False, "only": ["keeps"]},
        "plugins": [{"id": "web"}],
    }

    openrouter.provider.complete(
        model=MODEL, system="s", user="u", options=stored, api_key=SecretStr("sk-key")
    )

    assert openrouter.completions[0]["provider"] == {**RULES, "only": ["good"]}
    assert openrouter.completions[0]["plugins"] == [{"id": "web", "enabled": False}]


def test_web_search_is_off_in_every_request_and_in_the_stored_options() -> None:
    openrouter = OpenRouter(endpoint(MODEL, "good"))
    web_search_off = [{"id": "web", "enabled": False}]

    # Without options, as a run from before this rule stored them.
    openrouter.ask()

    assert openrouter.completions[0]["plugins"] == web_search_off
    assert openrouter.provider.request_options(MODEL)["plugins"] == web_search_off


def test_the_time_to_the_next_try_starts_when_the_failed_one_ends(clock: Clock) -> None:
    openrouter = OpenRouter()

    def fail_slowly() -> bytes:
        openrouter.lists_read += 1
        clock.now += 10
        raise LLMUnavailableError("slow")

    endpoints = PrivateEndpoints(fail_slowly)
    for _ in range(2):
        with pytest.raises(LLMUnavailableError):
            endpoints.of(MODEL)
        clock.now += RETRY_AFTER - 1
    assert openrouter.lists_read == 1

    clock.now += 1
    with pytest.raises(LLMUnavailableError):
        endpoints.of(MODEL)
    assert openrouter.lists_read == 2


def test_other_requests_use_a_valid_copy_while_one_reads_the_list(clock: Clock) -> None:
    content = json.dumps({"data": [endpoint(MODEL, "good")]}).encode()
    is_reading, may_end = threading.Event(), threading.Event()
    downloads = iter([lambda: None, lambda: (is_reading.set(), may_end.wait(10))])

    def download() -> bytes:
        next(downloads)()
        return content

    endpoints = PrivateEndpoints(download)
    endpoints.of(MODEL)
    clock.now += REFRESH_AFTER
    with ThreadPoolExecutor(2) as pool:
        reader = pool.submit(endpoints.of, MODEL)
        assert is_reading.wait(10)
        try:
            other = pool.submit(endpoints.of, MODEL).result(timeout=5)
        finally:
            may_end.set()
    assert [item.company for item in other] == ["good"]
    assert [item.company for item in reader.result()] == ["good"]


def test_a_copy_that_expires_during_a_failed_download_is_not_used(clock: Clock) -> None:
    content = json.dumps({"data": [endpoint(MODEL, "good")]}).encode()
    is_first = True

    def download() -> bytes:
        nonlocal is_first
        if is_first:
            is_first = False
            return content
        clock.now += 10
        raise LLMUnavailableError("slow")

    endpoints = PrivateEndpoints(download)
    endpoints.of(MODEL)
    clock.now += MAX_AGE - 5

    with pytest.raises(LLMUnavailableError, match="no posts were sent"):
        endpoints.of(MODEL)
