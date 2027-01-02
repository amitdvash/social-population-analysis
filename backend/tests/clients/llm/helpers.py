"""OpenRouter's public list of models, made up in the form the real one has."""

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


def listed(model: str, **changes: Any) -> dict[str, Any]:
    """A model that takes every option."""
    return {
        "id": model,
        "name": "Maker: Model",
        "architecture": {"input_modalities": ["text", "image"], "output_modalities": ["text"]},
        "context_length": 131_072,
        "supported_parameters": ALL_PARAMETERS,
        "pricing": {"prompt": "0.0000001", "completion": "0.0000004"},
        "top_provider": {"max_completion_tokens": 65_536},
        "reasoning": {"mandatory": True, "supported_efforts": ["high", "medium", "low"]},
        **changes,
    }


MODELS = [listed("openai/gpt-oss-20b"), listed("z-ai/glm-5.3:free")]


def with_models(
    answer: Callable[[httpx.Request], httpx.Response], models: Any = MODELS
) -> httpx.MockTransport:
    """Answer OpenRouter's list of models, and pass every other request on."""

    def handle(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v1/models":
            # It is public, so the user's key has no business there.
            assert "authorization" not in request.headers
            return httpx.Response(200, json={"data": models})
        return answer(request)

    return httpx.MockTransport(handle)
