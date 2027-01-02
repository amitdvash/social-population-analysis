import json
import threading
import time
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor

import fakeredis
import httpx
import pytest
from pydantic import JsonValue

from src.clients.llm import ollama
from src.clients.llm.exceptions import (
    LLMRequestError,
    LLMTimeoutError,
    LLMUnavailableError,
    PromptTooLongError,
)
from src.clients.llm.ollama import (
    MAX_REPLY_TOKENS,
    READINESS_KEPT_FOR,
    SLOT_EXPIRES_AFTER,
    TIMEOUT,
    OllamaProvider,
)
from src.clients.llm.registry import get_provider
from src.clients.llm.types import LLMReply
from src.config import LLMModel, settings


@pytest.fixture(autouse=True)
def redis(redis_server: fakeredis.FakeServer) -> fakeredis.FakeRedis:
    """The Redis that holds the slots of Ollama."""
    return fakeredis.FakeRedis(server=redis_server)


def complete(
    response: httpx.Response | Exception,
    requests: list[httpx.Request],
    options: Mapping[str, JsonValue] = OllamaProvider.options,
) -> LLMReply:
    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if isinstance(response, Exception):
            raise response
        return response

    provider = OllamaProvider(httpx.MockTransport(handler))
    return provider.complete(
        model="llama3.1:8b", system="instructions", user="posts", options=options
    )


def test_a_completion_sends_the_prompt_and_returns_the_reply() -> None:
    requests: list[httpx.Request] = []

    answer = {"model": "llama3.1:8b", "message": {"content": '{"1": "NA"}'}}
    reply = complete(httpx.Response(200, json=answer), requests)

    assert reply == ('{"1": "NA"}', "llama3.1:8b")
    [request] = requests
    assert str(request.url) == f"{settings.ollama_url}/api/chat"
    body = json.loads(request.content)
    assert body["model"] == "llama3.1:8b"
    assert body["messages"] == [
        {"role": "system", "content": "instructions"},
        {"role": "user", "content": "posts"},
    ]
    assert body["format"] == "json"
    assert body["stream"] is False
    assert body["truncate"] is False
    assert body["options"]["temperature"] == 0
    assert body["options"]["num_predict"] == MAX_REPLY_TOKENS
    # Posts are untrusted, so the model must not get tools a post could make it use.
    assert "tools" not in body


def test_the_number_of_threads_is_sent_but_not_recorded_as_an_option(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    requests: list[httpx.Request] = []
    answer = httpx.Response(200, json={"message": {"content": "{}"}})

    complete(answer, requests)
    monkeypatch.setattr(settings, "ollama_num_threads", 6)
    complete(answer, requests)

    unset, limited = (json.loads(request.content)["options"] for request in requests)
    assert unset == OllamaProvider.options
    assert limited == {**OllamaProvider.options, "num_thread": 6}
    # A run records the options, and a resume after a resize must still match them.
    assert "num_thread" not in OllamaProvider.options


def test_the_number_of_threads_keeps_the_options_of_the_run(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    requests: list[httpx.Request] = []
    answer = httpx.Response(200, json={"message": {"content": "{}"}})
    monkeypatch.setattr(settings, "ollama_num_threads", 6)

    complete(answer, requests, {"temperature": 0.5})

    assert json.loads(requests[0].content)["options"] == {"temperature": 0.5, "num_thread": 6}


@pytest.mark.parametrize(
    ("response", "message"),
    [
        (httpx.ConnectError("refused"), "not running"),
        (httpx.ReadTimeout("slow"), "too long"),
        (httpx.Response(404), "not installed"),
        (httpx.Response(400), "could not run"),
        (httpx.Response(500), "could not run"),
        (httpx.Response(200, text="not JSON"), "unexpected"),
        (httpx.Response(200, json={}), "unexpected"),
    ],
)
def test_a_failed_request_is_an_error(response: httpx.Response | Exception, message: str) -> None:
    with pytest.raises(LLMRequestError, match=message):
        complete(response, [])


@pytest.mark.parametrize("response", [httpx.ConnectError("refused"), httpx.Response(503)])
def test_a_temporary_failure_can_be_retried(response: httpx.Response | Exception) -> None:
    with pytest.raises(LLMUnavailableError):
        complete(response, [])


def test_a_request_that_takes_too_long_has_its_own_error() -> None:
    with pytest.raises(LLMTimeoutError):
        complete(httpx.ReadTimeout("slow"), [])


def test_a_request_holds_a_slot_until_it_is_answered(redis: fakeredis.FakeRedis) -> None:
    held: list[object] = []

    def handler(_: httpx.Request) -> httpx.Response:
        held.append(redis.zcard("slots:ollama"))
        return httpx.Response(200, json={"message": {"content": "{}"}})

    provider = OllamaProvider(httpx.MockTransport(handler))
    provider.complete(
        model="llama3.1:8b", system="instructions", user="posts", options=OllamaProvider.options
    )

    assert held == [1]
    assert redis.zcard("slots:ollama") == 0


def test_a_run_on_ollama_sends_one_request_at_a_time_unless_the_installation_allows_more(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "llm_parallel_requests", 8)
    assert OllamaProvider().parallel_requests("llama3.1:8b", None) == 1

    monkeypatch.setattr(settings, "ollama_num_parallel", 3)
    assert OllamaProvider().parallel_requests("llama3.1:8b", None) == 3


def test_several_local_models_get_one_request_at_a_time(monkeypatch: pytest.MonkeyPatch) -> None:
    models = [LLMModel(provider="ollama", model=name, label=name) for name in ("a:1b", "b:1b")]
    monkeypatch.setattr(settings, "llm_models", models)
    monkeypatch.setattr(settings, "ollama_num_parallel", 3)

    assert OllamaProvider().parallel_requests("a:1b", None) == 1


@pytest.mark.parametrize("allowed", [1, 3])
def test_all_runs_together_never_send_more_requests_than_allowed(
    monkeypatch: pytest.MonkeyPatch, allowed: int
) -> None:
    monkeypatch.setattr(settings, "ollama_num_parallel", allowed)
    monkeypatch.setattr(ollama, "PAUSE_FOR_OTHER_RUNS", 0)
    counting = threading.Lock()
    # Passes only when that many requests are open together, so fewer fail the test too.
    together = threading.Barrier(allowed, timeout=10)
    now = most = 0

    def handler(_: httpx.Request) -> httpx.Response:
        nonlocal now, most
        with counting:
            now += 1
            most = max(most, now)
        together.wait()
        with counting:
            now -= 1
        return httpx.Response(200, json={"message": {"content": "{}"}})

    def ask(_: int) -> LLMReply:
        # A provider of its own, like a run in another worker.
        provider = OllamaProvider(httpx.MockTransport(handler))
        return provider.complete(
            model="llama3.1:8b", system="instructions", user="posts", options=provider.options
        )

    with ThreadPoolExecutor(6) as runs:
        assert len(list(runs.map(ask, range(6)))) == 6

    assert most == allowed


def test_the_slot_of_a_worker_that_died_is_freed(redis: fakeredis.FakeRedis) -> None:
    redis.zadd("slots:ollama", {"died": time.time() - 1})

    assert complete(httpx.Response(200, json={"message": {"content": "{}"}}), [])[0] == "{}"


def test_runs_that_overlap_take_turns() -> None:
    order: list[str] = []
    both_ready = threading.Barrier(2)

    def handler(request: httpx.Request) -> httpx.Response:
        order.append(json.loads(request.content)["model"])
        return httpx.Response(200, json={"message": {"content": "{}"}})

    def run(name: str) -> None:
        provider = OllamaProvider(httpx.MockTransport(handler))
        both_ready.wait()
        for _ in range(3):
            provider.complete(
                model=name, system="instructions", user="posts", options=OllamaProvider.options
            )

    runs = [threading.Thread(target=run, args=(name,)) for name in ("a", "b")]
    for thread in runs:
        thread.start()
    for thread in runs:
        thread.join()

    assert sorted(order) == ["a", "a", "a", "b", "b", "b"]
    assert order[0] != order[1]


def test_a_failed_request_frees_ollama_for_the_next_one(redis: fakeredis.FakeRedis) -> None:
    with pytest.raises(LLMTimeoutError):
        complete(httpx.ReadTimeout("slow"), [])

    assert redis.zcard("slots:ollama") == 0


def test_a_slot_outlives_the_longest_request() -> None:
    assert TIMEOUT.connect + TIMEOUT.read < SLOT_EXPIRES_AFTER


def test_a_prompt_over_the_context_window_has_its_own_error() -> None:
    # Ollama 0.40.22's answer, as sent to a real server with "truncate": false.
    message = (
        "request (12020 tokens) exceeds the available context size (8192 tokens), try increasing it"
    )

    with pytest.raises(PromptTooLongError):
        complete(httpx.Response(400, json={"error": message}), [])


def revision(model: str, response: httpx.Response) -> str | None:
    return OllamaProvider(httpx.MockTransport(lambda _: response)).model_revision(model)


def test_the_revision_is_the_digest_of_the_installed_model() -> None:
    models = [{"name": "other:1b", "digest": "d1"}, {"name": "llama3.1:8b", "digest": "d2"}]

    assert revision("llama3.1:8b", httpx.Response(200, json={"models": models})) == "d2"


def test_a_model_without_a_tag_is_the_latest_one() -> None:
    models = [{"name": "llama3.1:8b", "digest": "d1"}, {"name": "llama3.1:latest", "digest": "d2"}]

    assert revision("llama3.1", httpx.Response(200, json={"models": models})) == "d2"


def test_the_revision_of_a_missing_model_is_an_error() -> None:
    with pytest.raises(LLMRequestError, match="not installed"):
        revision("llama3.1:8b", httpx.Response(200, json={"models": []}))


def readiness(answer: httpx.Response | Exception, requests: list[httpx.Request]) -> OllamaProvider:
    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if isinstance(answer, Exception):
            raise answer
        return answer

    return OllamaProvider(httpx.MockTransport(handler))


def test_only_a_downloaded_model_is_ready() -> None:
    models = [{"name": "llama3.1:8b", "digest": "d1"}]
    provider = readiness(httpx.Response(200, json={"models": models}), [])

    assert provider.unavailable_reason("llama3.1:8b") is None
    assert "downloading" in (provider.unavailable_reason("other:1b") or "")


def test_no_model_is_ready_when_ollama_is_down() -> None:
    provider = readiness(httpx.ConnectError("refused"), [])

    assert "not answering" in (provider.unavailable_reason("llama3.1:8b") or "")


def test_ollama_is_asked_about_its_models_once_in_a_few_seconds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = 1000.0
    monkeypatch.setattr(ollama.time, "monotonic", lambda: now)
    requests: list[httpx.Request] = []
    provider = readiness(httpx.Response(200, json={"models": []}), requests)

    provider.unavailable_reason("a")
    provider.unavailable_reason("b")
    assert len(requests) == 1

    now += READINESS_KEPT_FOR
    provider.unavailable_reason("a")
    assert len(requests) == 2


def test_the_provider_is_registered() -> None:
    assert isinstance(get_provider("ollama"), OllamaProvider)
