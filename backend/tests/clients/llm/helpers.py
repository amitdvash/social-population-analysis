"""OpenRouter's public list of companies, made up in the form the real one has."""

from collections.abc import Callable
from typing import Any

import httpx

ALL_PARAMETERS = [
    "max_tokens",
    "reasoning",
    "response_format",
    "temperature",
    "tool_choice",
    "tools",
]


def endpoint(model: str, tag: str, **changes: Any) -> dict[str, Any]:
    """One company's offer of a model, which keeps no posts and takes every option."""
    return {
        "name": f"{tag} | {model}",
        "model_id": model,
        "tag": tag,
        "context_length": 131_072,
        "max_completion_tokens": 65_536,
        "max_prompt_tokens": None,
        "supported_parameters": ALL_PARAMETERS,
        "pricing": {"prompt": "0.0000001", "completion": "0.0000005", "discount": 0},
        "native_tools": {},
        "status": 0,
        "safety_retention": False,
        **changes,
    }


ENDPOINTS = [
    endpoint("openai/gpt-oss-20b", "good-host/fp8"),
    endpoint("openai/gpt-oss-20b", "other-host"),
    endpoint("openai/gpt-oss-20b", "keeping-host/global", safety_retention=True),
    endpoint("z-ai/glm-5.3:free", "free-host/fp4"),
]


def with_endpoints(
    answer: Callable[[httpx.Request], httpx.Response], endpoints: list[Any] | None = None
) -> httpx.MockTransport:
    """Answer OpenRouter's list of companies, and pass every other request on."""
    listed = ENDPOINTS if endpoints is None else endpoints

    def handle(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v1/endpoints/zdr":
            # It is public, so the user's key has no business there.
            assert "authorization" not in request.headers
            return httpx.Response(200, json={"data": listed})
        return answer(request)

    return httpx.MockTransport(handle)
