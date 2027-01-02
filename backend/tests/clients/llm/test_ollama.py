import json
import threading
from collections.abc import Mapping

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
    LOCK_EXPIRES_AFTER,
    MAX_REPLY_TOKENS,
    READINESS_KEPT_FOR,
    TIMEOUT,
    OllamaProvider,
)
from src.clients.llm.registry import get_provider
from src.clients.llm.types import LLMReply
from src.config import settings


@pytest.fixture(autouse=True)
def redis(redis_server: fakeredis.FakeServer) -> fakeredis.FakeRedis:
    """The Redis that holds the lock on Ollama."""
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


def test_ollama_gets_one_request_at_a_time(redis: fakeredis.FakeRedis) -> None:
    locked: list[bool] = []

    def handler(_: httpx.Request) -> httpx.Response:
        locked.append(redis.lock("lock:ollama").locked())
        return httpx.Response(200, json={"message": {"content": "{}"}})

    provider = OllamaProvider(httpx.MockTransport(handler))
    provider.complete(
        model="llama3.1:8b", system="instructions", user="posts", options=OllamaProvider.options
    )

    assert locked == [True]
    assert not redis.lock("lock:ollama").locked()


def test_a_run_on_ollama_sends_one_request_at_a_time(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "llm_parallel_requests", 8)

    assert OllamaProvider().parallel_requests("llama3.1:8b", None) == 1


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

    assert not redis.lock("lock:ollama").locked()


def test_the_lock_outlives_the_longest_request() -> None:
    assert TIMEOUT.connect + TIMEOUT.read < LOCK_EXPIRES_AFTER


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
