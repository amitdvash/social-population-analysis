import json

import httpx
import pytest

from src.clients.llm.exceptions import LLMRequestError, LLMUnavailableError, PromptTooLongError
from src.clients.llm.ollama import MAX_REPLY_TOKENS, OllamaProvider
from src.clients.llm.registry import get_provider
from src.config import settings


def complete(response: httpx.Response | Exception, requests: list[httpx.Request]) -> str:
    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if isinstance(response, Exception):
            raise response
        return response

    provider = OllamaProvider(httpx.MockTransport(handler))
    return provider.complete(model="llama3.1:8b", system="instructions", user="posts")


def test_a_completion_sends_the_prompt_and_returns_the_reply() -> None:
    requests: list[httpx.Request] = []

    reply = complete(httpx.Response(200, json={"message": {"content": '{"1": "NA"}'}}), requests)

    assert reply == '{"1": "NA"}'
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


@pytest.mark.parametrize(
    ("response", "message"),
    [
        (httpx.ConnectError("refused"), "not running"),
        (httpx.ReadTimeout("slow"), "not running"),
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


@pytest.mark.parametrize(
    "response", [httpx.ConnectError("refused"), httpx.ReadTimeout("slow"), httpx.Response(503)]
)
def test_a_temporary_failure_can_be_retried(response: httpx.Response | Exception) -> None:
    with pytest.raises(LLMUnavailableError):
        complete(response, [])


def test_a_prompt_over_the_context_window_has_its_own_error() -> None:
    # Ollama 0.40.22's answer, as sent to a real server with "truncate": false.
    message = (
        "request (12020 tokens) exceeds the available context size (8192 tokens), try increasing it"
    )

    with pytest.raises(PromptTooLongError):
        complete(httpx.Response(400, json={"error": message}), [])


def revision(model: str, response: httpx.Response) -> str:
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


def test_the_provider_is_registered() -> None:
    assert isinstance(get_provider("ollama"), OllamaProvider)
