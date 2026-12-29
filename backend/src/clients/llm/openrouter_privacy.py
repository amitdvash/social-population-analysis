"""Which companies behind OpenRouter may get the posts: the one place that decides it."""

import logging
import re
import threading
import time
from collections import defaultdict
from collections.abc import Callable
from typing import Any, NamedTuple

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
# An account can turn plugins on for all its requests, and the rules above do not cover the services
# behind them. Web search would send words of the posts to a search engine. An account that forbids
# overriding its plugins still wins, so users are also told to turn it off there
# (openrouter.ai/docs/guides/features/plugins).
PLUGINS: list[JsonValue] = [{"id": "web", "enabled": False}]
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


class _Copy(NamedTuple):
    """The offers that may get posts, and when they were read; one value, so threads see both."""

    by_model: dict[str, list[Endpoint]]
    read_at: float


class PrivateEndpoints:
    """The offers that may get posts now, from OpenRouter's live list.

    Without a list from the last ``MAX_AGE`` it raises, so nothing is sent.
    """

    def __init__(self, download: Callable[[], bytes]) -> None:
        self._download = download
        # Held by the one thread that reads the list.
        self._reading = threading.Lock()
        self._copy: _Copy | None = None
        self._next_try_at = 0.0

    def of(self, model: str) -> list[Endpoint]:
        """Return the offers of this model that may get posts; empty if no company may.

        Raises:
            LLMUnavailableError: the list could not be read, and there is no recent copy.
        """
        return self.by_model().get(model, [])

    def by_model(self) -> dict[str, list[Endpoint]]:
        """Return the offers of every model that may get posts; see ``of``."""
        # Only a thread without a valid copy waits for another one's download.
        if self._reading.acquire(blocking=self._valid_copy() is None):
            try:
                if time.monotonic() >= self._next_try_at:
                    self._refresh()
            finally:
                self._reading.release()
        # Looked up again: the copy may have become too old during the download.
        by_model = self._valid_copy()
        if by_model is None:
            raise LLMUnavailableError(
                "OpenRouter's list of companies that do not keep posts could not be read, so "
                "no posts were sent. Try again in a few minutes; a run continues where it "
                "stopped."
            )
        return by_model

    def _valid_copy(self) -> dict[str, list[Endpoint]] | None:
        copy = self._copy
        if copy is None or time.monotonic() - copy.read_at >= MAX_AGE:
            return None
        return copy.by_model

    def routing(self, model: str) -> dict[str, JsonValue]:
        """Return the fields that keep the posts private; none if no company may get them."""
        companies = sorted({endpoint.company for endpoint in self.of(model)})
        # Never an empty "only", which could mean any company.
        if not companies:
            return {}
        return {"provider": {**RULES, "only": list[JsonValue](companies)}, "plugins": PLUGINS}

    def _refresh(self) -> None:
        # Before the download, so a slow one does not make the copy look newer.
        started = time.monotonic()
        try:
            by_model = _read(self._download())
        except (LLMRequestError, ValidationError, ValueError) as error:
            # Its type only: a validation error quotes the reply.
            logger.warning("OpenRouter's ZDR list was not read: %s", type(error).__name__)
            self._next_try_at = time.monotonic() + RETRY_AFTER
            return
        self._copy = _Copy(by_model, started)
        self._next_try_at = started + REFRESH_AFTER
