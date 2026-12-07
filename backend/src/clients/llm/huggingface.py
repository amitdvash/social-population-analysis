import logging
import time
from typing import override

import httpx
from pydantic import BaseModel, Field, ValidationError

from src.clients.llm.base import LLMProvider
from src.clients.llm.exceptions import LLMNotConfiguredError, LLMRequestError
from src.config import settings

logger = logging.getLogger(__name__)

URL = "https://router.huggingface.co/v1/chat/completions"
TIMEOUT_SECONDS = 60
# The wait before each retry of a request that failed for a passing reason.
RETRY_DELAYS_SECONDS = (2, 8)
# Some hosts cut replies at a few hundred tokens by default.
MAX_REPLY_TOKENS = 4096

REFUSALS = {
    401: "The language model service rejected the server's token.",
    402: "The language model account is out of credit.",
    403: "The language model service rejected the server's token.",
}


class ChatMessage(BaseModel):
    content: str


class ChatChoice(BaseModel):
    message: ChatMessage


class ChatResponse(BaseModel):
    """The part of the API's response that is used."""

    choices: list[ChatChoice] = Field(min_length=1)


class HuggingFaceProvider(LLMProvider):
    """Models hosted through Hugging Face Inference Providers.

    Name the host in the model id, e.g. ``meta-llama/Llama-3.1-8B-Instruct:coreweave``.
    Otherwise Hugging Face picks one per request: hosts quantize a model differently, so
    scores would not be reproducible, and not all of them support JSON replies.
    """

    def __init__(self, transport: httpx.BaseTransport | None = None) -> None:
        if not settings.hf_token:
            raise LLMNotConfiguredError
        self._client = httpx.Client(
            transport=transport,
            timeout=TIMEOUT_SECONDS,
            headers={"Authorization": f"Bearer {settings.hf_token.get_secret_value()}"},
        )

    @override
    def complete(self, *, model: str, system: str, user: str) -> str:
        body = {
            "model": model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": 0,
            "max_tokens": MAX_REPLY_TOKENS,
            "response_format": {"type": "json_object"},
        }
        for delay in (*RETRY_DELAYS_SECONDS, None):
            response = self._post(body)
            if response is not None and response.status_code != 429 and response.status_code < 500:
                return _read_reply(response)
            if delay is not None:
                time.sleep(delay)
        raise LLMRequestError("The language model service is unavailable. Try again later.")

    def _post(self, body: dict[str, object]) -> httpx.Response | None:
        """Return the response, or None if the connection failed."""
        try:
            response = self._client.post(URL, json=body)
        except httpx.TransportError as exc:
            # Only the type: the message of a malformed-header error quotes the token.
            logger.warning("Hugging Face request failed: %s", type(exc).__name__)
            return None
        if not response.is_success:
            # Not the body: an error may quote the posts that were sent.
            logger.warning("Hugging Face answered %s", response.status_code)
        return response


def _read_reply(response: httpx.Response) -> str:
    if not response.is_success:
        raise LLMRequestError(
            REFUSALS.get(
                response.status_code, "The language model service did not accept the request."
            )
        )
    try:
        return ChatResponse.model_validate_json(response.content).choices[0].message.content
    except ValidationError:
        # Not chained: the validation error quotes the response.
        raise LLMRequestError(
            "The language model service returned an unexpected response."
        ) from None
