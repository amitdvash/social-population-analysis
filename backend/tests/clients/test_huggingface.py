import json
import logging
from collections.abc import Callable

import httpx
import pytest
from pydantic import SecretStr

from src.clients.llm import huggingface
from src.clients.llm.exceptions import LLMNotConfiguredError, LLMRequestError
from src.clients.llm.huggingface import HuggingFaceProvider
from src.clients.llm.registry import get_provider
from src.config import settings

TOKEN = "test-token"
MODEL = "meta-llama/Llama-3.1-8B-Instruct:coreweave"
SUCCESS = httpx.Response(200, json={"choices": [{"message": {"content": '{"1": "NA"}'}}]})


@pytest.fixture(autouse=True)
def delays(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """Sets a token, and records the waits between attempts instead of waiting."""
    waited: list[float] = []
    monkeypatch.setattr(settings, "hf_token", SecretStr(TOKEN))
    monkeypatch.setattr(huggingface.time, "sleep", waited.append)
    return waited


def complete(handler: Callable[[httpx.Request], httpx.Response]) -> str:
    provider = HuggingFaceProvider(httpx.MockTransport(handler))
    return provider.complete(model=MODEL, system="instructions", user="secret post")


def test_a_completion_sends_the_prompt_and_returns_the_reply() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return SUCCESS

    assert complete(handler) == '{"1": "NA"}'

    [request] = requests
    assert str(request.url) == "https://router.huggingface.co/v1/chat/completions"
    assert request.headers["Authorization"] == f"Bearer {TOKEN}"
    body = json.loads(request.content)
    assert body["model"] == MODEL
    assert body["messages"] == [
        {"role": "system", "content": "instructions"},
        {"role": "user", "content": "secret post"},
    ]
    assert body["temperature"] == 0
    assert body["response_format"] == {"type": "json_object"}


@pytest.mark.parametrize("failure", [429, 500, 503, httpx.ConnectError, httpx.ReadTimeout])
def test_a_passing_failure_is_retried(
    failure: int | type[httpx.TransportError], delays: list[float]
) -> None:
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 3:
            return SUCCESS
        if isinstance(failure, int):
            return httpx.Response(failure)
        raise failure("failed")

    assert complete(handler) == '{"1": "NA"}'
    assert delays == [2, 8]


def test_a_lasting_failure_is_an_error_after_the_last_attempt(delays: list[float]) -> None:
    with pytest.raises(LLMRequestError, match="unavailable"):
        complete(lambda request: httpx.Response(503))

    assert delays == [2, 8]


@pytest.mark.parametrize(
    ("status", "message"),
    [(401, "token"), (402, "credit"), (403, "token"), (400, "did not accept")],
)
def test_a_refused_request_is_not_retried(status: int, message: str, delays: list[float]) -> None:
    with pytest.raises(LLMRequestError, match=message):
        complete(lambda request: httpx.Response(status))

    assert delays == []


@pytest.mark.parametrize(
    "body", ["not JSON", "{}", '{"choices": []}', '{"choices": [{"message": {"content": null}}]}']
)
def test_an_unexpected_response_is_an_error(body: str) -> None:
    with pytest.raises(LLMRequestError, match="unexpected"):
        complete(lambda request: httpx.Response(200, text=body))


def test_neither_the_token_nor_the_posts_are_logged(caplog: pytest.LogCaptureFixture) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        # What httpx raises for a token with a stray line break.
        raise httpx.LocalProtocolError(f"Illegal header value b'Bearer {TOKEN}'")

    with caplog.at_level(logging.DEBUG), pytest.raises(LLMRequestError) as error:
        complete(handler)
    with caplog.at_level(logging.DEBUG), pytest.raises(LLMRequestError):
        complete(lambda request: httpx.Response(400, text="bad input: secret post"))

    assert error.value.__cause__ is None and error.value.__context__ is None
    assert TOKEN not in caplog.text
    assert "secret post" not in caplog.text


@pytest.mark.parametrize("token", [None, SecretStr("")])
def test_a_missing_token_is_an_error(
    token: SecretStr | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "hf_token", token)

    with pytest.raises(LLMNotConfiguredError):
        get_provider("huggingface")


def test_the_provider_is_registered() -> None:
    assert isinstance(get_provider("huggingface"), HuggingFaceProvider)
