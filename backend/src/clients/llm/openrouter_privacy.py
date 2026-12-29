"""Which companies behind OpenRouter may get the posts: the one place that decides it."""

import logging
import re
import threading
import time
from collections import defaultdict
from collections.abc import Callable
from typing import Any

from pydantic import BaseModel, Field, JsonValue, ValidationError

from src.clients.llm.exceptions import LLMRequestError, LLMUnavailableError
from src.clients.llm.listed import Lenient, Price, RawList, TokenCount

logger = logging.getLogger(__name__)

# Public, without a key: what each company that runs a model promises about the posts
# (openrouter.ai/docs/guides/features/zdr).
ENDPOINTS_PATH = "/endpoints/zdr"
# Seconds. The list is read again after the first, and never used after the second: a company may
# change its policy during a run. Between them, a failure to read it stops no run.
REFRESH_AFTER = 600
MAX_AGE = 3600
# Seconds without another try after a failure, so the requests in flight do not each wait for one.
RETRY_AFTER = 15
# What every request asks for, whatever the user's account allows there.
RULES: dict[str, JsonValue] = {
    # Only companies that do not train on the posts and do not routinely store them.
    # The first alone still allows one that stores them and does not train.
    "data_collection": "deny",
    "zdr": True,
    # Only companies that apply every option of the request, instead of ignoring one.
    "require_parameters": True,
}
_COMPANY = re.compile(r"[a-z0-9][a-z0-9-]{0,99}")


class _Pricing(BaseModel):
    # In USD for one token.
    prompt: Price = None
    completion: Price = None
    web_search: Price = None


class Endpoint(BaseModel):
    """One company's offer of one model, as the list has it."""

    model_id: str
    # The company, and after a "/" its variant, e.g. "deepinfra/fp8".
    tag: str
    # As it came: a type would turn 0 or "false" into False.
    safety_retention: Any = None
    supported_parameters: Lenient[frozenset[str]] = None
    native_tools: Lenient[dict[str, Any]] = None
    context_length: TokenCount = None
    max_prompt_tokens: TokenCount = None
    max_completion_tokens: TokenCount = None
    pricing: Lenient[_Pricing] = Field(default=None)

    @property
    def company(self) -> str:
        return self.tag.split("/")[0].strip().lower()


def _allowed(endpoints: list[Endpoint]) -> list[Endpoint]:
    """Return the offers of one model that may get posts.

    "Safety Retention" companies may keep posts to prevent abuse, and ``RULES`` still let them in
    if the user's account does. A company is left out with all its offers unless every one of them
    says that it keeps nothing, since a request can only name the company.
    """
    keeping = {item.company for item in endpoints if item.safety_retention is not False}
    return [
        item
        for item in endpoints
        if item.company not in keeping and _COMPANY.fullmatch(item.company)
    ]


def _read(content: bytes) -> dict[str, list[Endpoint]]:
    """Return the offers that may get posts, by model.

    Raises:
        ValidationError, ValueError: the list is not in the known form. An entry without a model
            or a company fails it all: it may be the one that says a company keeps posts.
    """
    by_model: dict[str, list[Endpoint]] = defaultdict(list)
    for entry in RawList.model_validate_json(content).data:
        endpoint = Endpoint.model_validate(entry)
        by_model[endpoint.model_id].append(endpoint)
    if not by_model:
        raise ValueError("the list is empty")
    return {model: _allowed(endpoints) for model, endpoints in by_model.items()}


class PrivateEndpoints:
    """The offers that may get posts now, from OpenRouter's live list.

    Without a list from the last ``MAX_AGE`` it raises, so nothing is sent.
    """

    def __init__(self, download: Callable[[], bytes]) -> None:
        self._download = download
        self._lock = threading.Lock()
        self._by_model: dict[str, list[Endpoint]] | None = None
        self._read_at = 0.0
        self._next_try_at = 0.0

    def of(self, model: str) -> list[Endpoint]:
        """Return the offers of this model that may get posts; empty if no company may.

        Raises:
            LLMUnavailableError: the list could not be read, and there is no recent copy.
        """
        return self.by_model().get(model, [])

    def by_model(self) -> dict[str, list[Endpoint]]:
        """Return the offers of every model that may get posts; see ``of``."""
        with self._lock:
            now = time.monotonic()
            if now >= self._next_try_at:
                self._refresh(now)
            if self._by_model is None or now - self._read_at >= MAX_AGE:
                raise LLMUnavailableError(
                    "OpenRouter's list of companies that do not keep posts could not be read, so "
                    "no posts were sent. Try again in a few minutes; a run continues where it "
                    "stopped."
                )
            return self._by_model

    def routing(self, model: str) -> dict[str, JsonValue]:
        """Return the request's "provider" field, or an empty one if no company may get posts."""
        companies = sorted({endpoint.company for endpoint in self.of(model)})
        # Never an empty "only", which could mean any company.
        return {"provider": {**RULES, "only": list[JsonValue](companies)}} if companies else {}

    def _refresh(self, now: float) -> None:
        try:
            self._by_model = _read(self._download())
        except (LLMRequestError, ValidationError, ValueError) as error:
            # Its type only: a validation error quotes the reply.
            logger.warning("OpenRouter's ZDR list was not read: %s", type(error).__name__)
            self._next_try_at = now + RETRY_AFTER
            return
        self._read_at = now
        self._next_try_at = now + REFRESH_AFTER
