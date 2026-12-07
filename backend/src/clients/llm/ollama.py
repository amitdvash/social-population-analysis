import logging
from typing import override

import httpx
from pydantic import BaseModel, ValidationError

from src.clients.llm.base import LLMProvider
from src.clients.llm.exceptions import LLMRequestError
from src.config import settings

logger = logging.getLogger(__name__)

# The first request also loads the model, which can take a minute.
TIMEOUT_SECONDS = 300
# Ollama's default can be as low as 4096 tokens; a larger window needs more GPU memory.
CONTEXT_TOKENS = 8192


class ChatMessage(BaseModel):
    content: str


class ChatResponse(BaseModel):
    """The part of the API's response that is used."""

    message: ChatMessage


class OllamaProvider(LLMProvider):
    """Models that run on this machine through Ollama, so posts are not sent out."""

    def __init__(self, transport: httpx.BaseTransport | None = None) -> None:
        self._client = httpx.Client(
            base_url=settings.ollama_url, transport=transport, timeout=TIMEOUT_SECONDS
        )

    @override
    def complete(self, *, model: str, system: str, user: str) -> str:
        body = {
            "model": model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "stream": False,
            "format": "json",
            # Fail instead of silently dropping the start of a long prompt.
            "truncate": False,
            "options": {"temperature": 0, "num_ctx": CONTEXT_TOKENS},
        }
        try:
            response = self._client.post("/api/chat", json=body)
        except httpx.TransportError as exc:
            raise LLMRequestError("Ollama is not running or did not answer.") from exc
        if response.status_code == 404:
            raise LLMRequestError("The model is not installed in Ollama.")
        if not response.is_success:
            # Not the body: an error may quote the posts that were sent.
            logger.warning("Ollama answered %s", response.status_code)
            raise LLMRequestError("Ollama could not run the request.")
        try:
            return ChatResponse.model_validate_json(response.content).message.content
        except ValidationError:
            # Not chained: the validation error quotes the response.
            raise LLMRequestError("Ollama returned an unexpected response.") from None
