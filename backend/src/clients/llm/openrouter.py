from collections.abc import Sequence
from datetime import UTC, datetime, time, timedelta
from typing import Annotated, Any, ClassVar, override

import httpx
from pydantic import (
    AwareDatetime,
    BaseModel,
    Field,
    FiniteFloat,
    JsonValue,
    SecretStr,
    ValidationError,
)

from src.clients.llm.exceptions import LLMRequestError, LLMUnavailableError
from src.clients.llm.listed import RawList, clean_label, is_model_name
from src.clients.llm.openai_compatible import LIST_SECONDS, OpenAICompatibleProvider
from src.clients.llm.openrouter_privacy import (
    ENDPOINTS_PATH,
    PLUGINS,
    RULES,
    Endpoint,
    PrivateEndpoints,
)
from src.clients.llm.types import (
    FreePlanLimits,
    ListedModel,
    LLMUsage,
    ModelPrice,
    OfferedModel,
    Quota,
    QuotaUnit,
)

# Of the reasoning and the reply together. More than Groq gets, whose free plan limits tokens:
# GLM always reasons, and a reply that is cut off is lost. Not much more, because a reply that
# takes over REQUEST_SECONDS is lost too.
MAX_REPLY_TOKENS = 4096
# What openrouter.ai/docs/api/reference/limits allows an account that bought under 10 credits,
# over all its ":free" models, read on 28/12/2026. With more it is 1,000 a day.
FREE_PLAN = FreePlanLimits(requests_per_minute=20, requests_per_day=50)
# In all, for the account's usage: a page waits for it.
USAGE_SECONDS = 4
# The free variant of a model: the same weights, counted by the free models' daily limit.
FREE_SUFFIX = ":free"
REASONING = "reasoning"
# The options every request has, by their names in OpenRouter's lists.
REQUIRED_PARAMETERS = {"max_tokens", "response_format", "temperature"}
# In the names of models that search or run several agents, which their fields do not always show.
SELF_ACTING_MARKS = (":online", "-search", "deep-research", "multi-agent")


class _KeyReply(BaseModel):
    data: dict[str, Any]


class _FreeRequests(BaseModel):
    """The day's requests to every ":free" model together."""

    limit: Annotated[int, Field(ge=0)]
    remaining: int


class _Budget(BaseModel):
    """The limit in USD that stops the key's paid requests first."""

    limit_usd: FiniteFloat
    # Below zero once a request cost more than what was left.
    remaining_usd: FiniteFloat
    resets_at: AwareDatetime | None


class OpenRouterProvider(OpenAICompatibleProvider):
    """Passes each request to a company that runs the model (openrouter.ai/docs)."""

    label = "OpenRouter"
    # What ``PrivateEndpoints`` and ``RULES`` ensure.
    posts_policy = (
        "OpenRouter models run only at companies that OpenRouter lists as not storing posts or "
        "training on them."
    )
    base_url = "https://openrouter.ai/api/v1"
    options: ClassVar[dict[str, JsonValue]] = {
        "temperature": 0,
        "max_tokens": MAX_REPLY_TOKENS,
        "response_format": {"type": "json_object"},
        "reasoning": {"effort": "low", "exclude": True},
        # Without the companies, which are looked up again for every request.
        "provider": RULES,
        "plugins": PLUGINS,
    }
    recommended_models = (
        # On 28/12/2026 the only free text model in openrouter.ai/api/v1/endpoints/zdr that
        # takes every option above. Its one company may leave that list at any time, and runs
        # then stop with no_host_message.
        OfferedModel(
            model_id="glm-5.3",
            model="z-ai/glm-5.3:free",
            label="GLM 5.3",
            price=ModelPrice.FREE,
            free_plan=FREE_PLAN,
        ),
        OfferedModel(
            model_id="gpt-oss-120b",
            model="openai/gpt-oss-120b",
            label="GPT-OSS 120B",
            price=ModelPrice.PAID,
        ),
        OfferedModel(
            model_id="gpt-oss-20b",
            model="openai/gpt-oss-20b",
            label="GPT-OSS 20B",
            price=ModelPrice.PAID,
        ),
    )
    # openrouter.ai/docs/api_reference/errors-and-debugging, "Retry-After header".
    account_limit_header = "x-ratelimit-reset"
    no_host_message = (
        "No company that OpenRouter works with can run this model now under the platform's rules: "
        "it must not train on the posts or keep them, and must support the run's settings. "
        "OpenRouter may also have stopped offering the model. "
        "Check the privacy settings of your OpenRouter account, try again later, or start a "
        "run with another model."
    )

    def __init__(self, transport: httpx.BaseTransport | None = None) -> None:
        super().__init__(transport)
        self._private_endpoints = PrivateEndpoints(
            lambda: self._get(ENDPOINTS_PATH, None, LIST_SECONDS, "who may get posts")
        )

    @override
    @classmethod
    def price_of(cls, model: str) -> ModelPrice:
        """See ``LLMProvider.price_of``. The name decides which daily limit counts it."""
        return ModelPrice.FREE if model.endswith(FREE_SUFFIX) else ModelPrice.PAID

    @override
    @classmethod
    def free_plan_of(cls, model: str) -> FreePlanLimits | None:
        return FREE_PLAN if model.endswith(FREE_SUFFIX) else None

    @override
    @classmethod
    def weights_of(cls, model: str) -> str:
        return model.removesuffix(FREE_SUFFIX)

    @override
    def list_models(self, api_key: SecretStr | None) -> list[ListedModel]:
        """See ``LLMProvider.list_models``. Both lists are public, so no key is sent."""
        content = self._get("/models", None, LIST_SECONDS, "its models")
        try:
            entries = RawList.model_validate_json(content).data
        except ValidationError:
            # Not chained: the validation error quotes the reply.
            entries = []
        if not entries:
            raise LLMUnavailableError(f"{self.label} did not report its models.")
        endpoints = self._private_endpoints.by_model()
        listed = []
        for entry in entries:
            model = entry.get("id")
            if not is_model_name(model) or not _is_text_only(entry.get("architecture")):
                continue
            item = _describe(model, entry.get("name"), endpoints.get(model, []))
            if item is not None:
                listed.append(item)
        return listed

    @override
    def request_options(self, model: str) -> dict[str, JsonValue]:
        """See ``LLMProvider.request_options``.

        "require_parameters" leaves out every company that does not take an option, so a model that
        does not reason must not get the option for it.
        """
        usable = _usable(self._private_endpoints.of(model))
        if not usable:
            raise LLMRequestError(self.no_host_message)
        return {
            name: value
            for name, value in self.options.items()
            if name != REASONING or _can_reason(usable)
        }

    @override
    def _routing(self, model: str) -> dict[str, JsonValue]:
        routing = self._private_endpoints.routing(model)
        if not routing:
            raise LLMRequestError(self.no_host_message)
        return routing

    @override
    def usage(self, api_key: SecretStr, models: Sequence[str]) -> LLMUsage:
        """See ``LLMProvider.usage``. Read live from openrouter.ai/docs/api/reference/limits."""
        content = self._get("/key", api_key, USAGE_SECONDS, "your usage")
        try:
            info = _KeyReply.model_validate_json(content).data
        except ValidationError:
            # The validation error quotes the reply, so it goes no further.
            info = {}
        is_free = info.get("is_free_tier")
        free = tuple(model for model in models if self.price_of(model) is ModelPrice.FREE)
        paid = tuple(model for model in models if self.price_of(model) is ModelPrice.PAID)
        quotas = (self._free_quota(info, free), self._paid_quota(info, paid))
        return LLMUsage(
            quotas=tuple(quota for quota in quotas if quota and quota.models),
            is_paid=not is_free if isinstance(is_free, bool) else None,
        )

    def _free_quota(self, info: dict[str, Any], models: tuple[str, ...]) -> Quota | None:
        requests = _parse(_FreeRequests, info.get("free_model_daily_requests"))
        if requests is None:
            return None
        tomorrow = datetime.now(UTC).date() + timedelta(days=1)
        return Quota(
            models=models,
            unit=QuotaUnit.DAILY_REQUESTS,
            limit=requests.limit,
            remaining=max(requests.remaining, 0),
            resets_at=datetime.combine(tomorrow, time(), UTC),
        )

    def _paid_quota(self, info: dict[str, Any], models: tuple[str, ...]) -> Quota | None:
        # Null says that nothing limits the key; a missing field says nothing.
        if "effective_budget" not in info:
            return None
        if info["effective_budget"] is None:
            return Quota(models=models, unit=QuotaUnit.USD, limit=None, remaining=None)
        budget = _parse(_Budget, info["effective_budget"])
        if budget is None:
            return None
        return Quota(
            models=models,
            unit=QuotaUnit.USD,
            limit=budget.limit_usd,
            remaining=max(budget.remaining_usd, 0),
            resets_at=budget.resets_at,
        )


def _is_text_only(architecture: Any) -> bool:
    if not isinstance(architecture, dict):
        return False
    inputs = architecture.get("input_modalities")
    return (
        isinstance(inputs, list)
        and "text" in inputs
        and architecture.get("output_modalities") == ["text"]
    )


def _acts_by_itself(model: str, endpoints: list[Endpoint]) -> bool:
    """Whether the model uses tools or searches the web without being given a tool.

    No field says it, so this takes any sign of it. A model that only accepts tools is fine, since
    requests give none.
    """
    return any(mark in model for mark in SELF_ACTING_MARKS) or any(
        # Settings of a built-in search.
        "web_search_options" in (item.supported_parameters or ())
        # A tool of the company's own on a model that callers cannot give tools.
        or (item.native_tools and "tools" not in (item.supported_parameters or ()))
        # A price for searches, with no tool that a caller would turn on for them.
        or (item.pricing and item.pricing.web_search and not item.native_tools)
        for item in endpoints
    )


def _usable(endpoints: list[Endpoint]) -> list[Endpoint]:
    """Return the offers a request can go to: one that takes its options and gives a whole reply.

    When some of them take the reasoning option, only those: it is then sent.
    """
    usable = [
        item
        for item in endpoints
        if (item.supported_parameters or frozenset()) >= REQUIRED_PARAMETERS
        and (item.max_completion_tokens or MAX_REPLY_TOKENS) >= MAX_REPLY_TOKENS
    ]
    return [item for item in usable if REASONING in (item.supported_parameters or ())] or usable


def _can_reason(usable: list[Endpoint]) -> bool:
    return all(REASONING in (item.supported_parameters or ()) for item in usable)


def _describe(model: str, name: Any, endpoints: list[Endpoint]) -> ListedModel | None:
    """Return the model as a user may add it, or None if no request on it could run."""
    if _acts_by_itself(model, endpoints):
        return None
    usable = [item for item in _usable(endpoints) if item.context_length]
    if not usable:
        return None
    # The two prices of one company, not the lowest of each.
    prices = [
        (_per_million(item.pricing.prompt), _per_million(item.pricing.completion))
        for item in usable
        if item.pricing and item.pricing.prompt is not None and item.pricing.completion is not None
    ]
    input_price, output_price = min(prices, key=sum, default=(None, None))
    return ListedModel(
        model=model,
        label=clean_label(name, model),
        price=OpenRouterProvider.price_of(model),
        context_tokens=max(item.context_length or 0 for item in usable),
        max_prompt_tokens=max(_prompt_room(item) for item in usable),
        input_price=input_price,
        output_price=output_price,
    )


def _per_million(price: float) -> float:
    # Rounded, or 0.0000001 would become 0.09999999999999999.
    return round(price * 1_000_000, 6)


def _prompt_room(endpoint: Endpoint) -> int:
    room = (endpoint.context_length or 0) - MAX_REPLY_TOKENS
    return min(room, endpoint.max_prompt_tokens or room)


def _parse[T: BaseModel](model: type[T], value: Any) -> T | None:
    """Return the value as the model, or None: one field of a new form hides only itself."""
    try:
        return model.model_validate(value)
    except ValidationError:
        return None
