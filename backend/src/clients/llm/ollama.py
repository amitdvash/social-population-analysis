import logging
import time
from collections.abc import Mapping
from typing import Any, ClassVar, override

import httpx
from pydantic import BaseModel, JsonValue, SecretStr, ValidationError

from src.clients.llm.base import LLMProvider
from src.clients.llm.exceptions import (
    LLMRequestError,
    LLMTimeoutError,
    LLMUnavailableError,
    PromptTooLongError,
)
from src.clients.llm.types import LLMReply
from src.clients.redis import take_slot
from src.config import settings

logger = logging.getLogger(__name__)

# The first request also loads the model, which can take a minute. Two late replies for
# one author, with the waits for a short outage, must end within the 10 minutes a batch may take
# (ADR 0005), not counting the wait for other runs' requests.
TIMEOUT = httpx.Timeout(170, connect=10)
# Longer than any request, so a slot never expires while Ollama still works on its request.
SLOT_EXPIRES_AFTER = 240
# Seconds. A waiting run tries for a slot every 0.1 s, so without a pause longer than that the
# run that just had one takes it again, and the others wait until that run ends.
PAUSE_FOR_OTHER_RUNS = 0.2
# Seconds. Pages ask whether the models are ready on every load, so the answer is kept for a
# moment, and an Ollama that hangs does not hang them.
READINESS_TIMEOUT = 3
READINESS_KEPT_FOR = 5
# Ollama's default can be as low as 4096 tokens; a larger window needs more GPU memory.
CONTEXT_TOKENS = 8192
# Without a limit, a model that never ends its JSON runs until the timeout. A questionnaire
# of 50 items needs about 600.
MAX_REPLY_TOKENS = 1024
MODEL_NOT_INSTALLED = "The model is not installed in Ollama."


class ChatMessage(BaseModel):
    content: str


class ChatResponse(BaseModel):
    """The part of the API's response that is used."""

    message: ChatMessage
    model: str | None = None


class InstalledModel(BaseModel):
    name: str
    digest: str


class TagsResponse(BaseModel):
    """The models installed in Ollama."""

    models: list[InstalledModel]


class OllamaProvider(LLMProvider):
    """Models that run on this machine through Ollama, so posts are not sent out."""

    label = "Ollama"
    needs_api_key = False
    sends_posts_out = False
    options: ClassVar[dict[str, JsonValue]] = {
        "temperature": 0,
        "num_ctx": CONTEXT_TOKENS,
        "num_predict": MAX_REPLY_TOKENS,
    }

    def __init__(self, transport: httpx.BaseTransport | None = None) -> None:
        self._client = httpx.Client(
            base_url=settings.ollama_url, transport=transport, timeout=TIMEOUT
        )
        # None when Ollama did not answer.
        self._ready_models: set[str] | None = None
        self._ready_models_expire_at = 0.0

    @override
    def complete(
        self,
        *,
        model: str,
        system: str,
        user: str,
        options: Mapping[str, JsonValue],
        api_key: SecretStr | None = None,
    ) -> LLMReply:
        body: dict[str, Any] = {
            "model": model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "stream": False,
            "format": "json",
            # Fail instead of silently dropping the start of a long prompt.
            "truncate": False,
            "options": dict(options),
        }
        # Not in self.options, which a run records as part of what decides its answers: a resume
        # must still work after the installation was resized.
        if settings.ollama_num_threads:
            body["options"] = {**options, "num_thread": settings.ollama_num_threads}
        # Waiting here and not in Ollama's queue keeps the wait out of the timeout, so runs that
        # overlap do not fail each other.
        with take_slot("ollama", _requests_at_once(), SLOT_EXPIRES_AFTER):
            response = self._request("POST", "/api/chat", ChatResponse, body)
        time.sleep(PAUSE_FOR_OTHER_RUNS)
        return LLMReply(response.message.content, response.model)

    @override
    def parallel_requests(self, model: str, api_key: SecretStr | None) -> int:
        """See ``LLMProvider.parallel_requests``. All runs together share the slots.

        With several slots, one more author than that: it waits for a slot, and takes the one that
        would otherwise stay empty during ``PAUSE_FOR_OTHER_RUNS``.
        """
        slots = _requests_at_once()
        return slots + 1 if slots > 1 else 1

    @override
    def unavailable_reason(self, model: str) -> str | None:
        if time.monotonic() >= self._ready_models_expire_at:
            try:
                tags = self._request("GET", "/api/tags", TagsResponse, timeout=READINESS_TIMEOUT)
                self._ready_models = {installed.name for installed in tags.models}
            except LLMRequestError:
                self._ready_models = None
            self._ready_models_expire_at = time.monotonic() + READINESS_KEPT_FOR
        if self._ready_models is None:
            return "The local model service is not answering."
        if _full_name(model) not in self._ready_models:
            # Ollama lists a model only once its download is complete.
            return "The model is not ready: it is still downloading on the server, or missing."
        return None

    @override
    def model_revision(self, model: str) -> str:
        for installed in self._request("GET", "/api/tags", TagsResponse).models:
            if installed.name == _full_name(model):
                return installed.digest
        raise LLMRequestError(MODEL_NOT_INSTALLED)

    def _request[R: BaseModel](
        self,
        method: str,
        path: str,
        response_type: type[R],
        body: dict[str, Any] | None = None,
        timeout: httpx.Timeout | float = TIMEOUT,
    ) -> R:
        try:
            response = self._client.request(method, path, json=body, timeout=timeout)
        except httpx.ReadTimeout as exc:
            raise LLMTimeoutError("Ollama took too long to answer.") from exc
        except httpx.TransportError as exc:
            raise LLMUnavailableError("Ollama is not running or did not answer.") from exc
        if response.status_code == 404:
            raise LLMRequestError(MODEL_NOT_INSTALLED)
        if response.status_code == 400 and "context size" in response.text:
            raise PromptTooLongError("The posts are too long for the model.")
        if not response.is_success:
            # Not the body: an error may quote the posts that were sent.
            logger.warning("Ollama answered %s", response.status_code)
            error = LLMUnavailableError if response.is_server_error else LLMRequestError
            raise error("Ollama could not run the request.")
        try:
            return response_type.model_validate_json(response.content)
        except ValidationError:
            # Not chained: the validation error quotes the response.
            raise LLMRequestError("Ollama returned an unexpected response.") from None


def _requests_at_once() -> int:
    """How many requests all runs together may have at Ollama.

    One when the installation has several local models. They may not fit in memory together, and a
    request for one would then wait inside Ollama, past its timeout, for the other's to finish.
    """
    local_models = [model for model in settings.llm_models if model.provider == "ollama"]
    return settings.ollama_num_parallel if len(local_models) <= 1 else 1


def _full_name(model: str) -> str:
    """Ollama lists every model with its tag, and reads a name without one as ":latest"."""
    return model if ":" in model else f"{model}:latest"
