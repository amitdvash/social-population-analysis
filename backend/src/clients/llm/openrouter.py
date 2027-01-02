import logging
import time as clock
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime, time, timedelta
from typing import Annotated, Any, ClassVar, Literal, override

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
from src.clients.llm.listed import (
    Lenient,
    Price,
    RawList,
    TokenCount,
    clean_label,
    is_model_name,
)
from src.clients.llm.openai_compatible import LIST_SECONDS, OpenAICompatibleProvider
from src.clients.llm.types import (
    FreePlanLimits,
    ListedModel,
    LLMReply,
    LLMUsage,
    ModelAbilities,
    ModelPrice,
    OfferedModel,
    Quota,
    QuotaUnit,
    ReasoningLevel,
)

logger = logging.getLogger(__name__)

# Of the reasoning and the reply together. More than Groq gets, whose free plan limits tokens:
# GLM always reasons, and a reply that is cut off is lost. Not much more, because a reply that
# takes over REQUEST_SECONDS is lost too.
MAX_REPLY_TOKENS = 4096
# The same by level. More reasoning needs more room, or the reply after it is cut off.
REPLY_TOKENS = {
    ReasoningLevel.LOW: MAX_REPLY_TOKENS,
    ReasoningLevel.MEDIUM: 8192,
    ReasoningLevel.HIGH: 16_384,
}
# What openrouter.ai/docs/api/reference/limits allows an account that bought under 10 credits,
# over all its ":free" models, read on 28/12/2026. With more it is 1,000 a day.
FREE_PLAN = FreePlanLimits(requests_per_minute=20, requests_per_day=50)
# In all, for the account's usage: a page waits for it.
USAGE_SECONDS = 4
# The free variant of a model: the same weights, counted by the free models' daily limit.
FREE_SUFFIX = ":free"
# The options every request has, by their names in OpenRouter's list.
REQUIRED_PARAMETERS = {"max_tokens", "response_format"}
# The ones only some models take; "require_parameters" would leave out every company of another.
OPTIONAL_PARAMETERS = {"temperature", "reasoning"}
EFFORT = ReasoningLevel.LOW.value
# A post is untrusted text, and results must be comparable, so no request searches the web, also
# when the user's account turns its plugins on for every request. An account that forbids
# overriding its plugins still wins, so users are also told to turn it off there
# (openrouter.ai/docs/guides/features/plugins).
PLUGINS: list[JsonValue] = [{"id": "web", "enabled": False}]
# Seconds. Prices and models change slowly, and the run form must not wait for them each time.
MODELS_MAX_AGE = 3600
# Seconds. The run form asks about each of its models on every load, so after one failed read it
# does not wait for the list again and again.
FAILED_READ_KEPT_FOR = 60
# In the names of models that search or run several agents, which their fields do not always show.
SELF_ACTING_MARKS = (":online", "-search", "deep-research", "multi-agent")
# Not one fixed model: OpenRouter's own routers pick one for each request, and a "~" name moves to
# the maker's newest model. A ":batch" variant answers through another, delayed API.
ROUTER_PREFIXES = ("openrouter/", "~")
BATCH_SUFFIX = ":batch"


class _PriceOverride(BaseModel):
    """Another price, at some hours or for prompts from some length."""

    min_prompt_tokens: Any = None
    prompt: Price = None
    completion: Price = None


class _Pricing(BaseModel):
    """In USD for one token."""

    # Negative, and so None, for a router, whose price is that of the model it picks.
    prompt: Price = None
    completion: Price = None
    web_search: Price = None
    overrides: Lenient[list[Lenient[_PriceOverride]]] = None


class _Architecture(BaseModel):
    input_modalities: list[Any] = []
    output_modalities: list[Any] = []


class _TopProvider(BaseModel):
    max_completion_tokens: TokenCount = None


class _Reasoning(BaseModel):
    supported_efforts: Lenient[list[Any]] = None


class _Model(BaseModel):
    """One model, with what its companies take between them."""

    id: Any = None
    name: Any = None
    architecture: Lenient[_Architecture] = None
    context_length: TokenCount = None
    supported_parameters: Lenient[frozenset[str]] = None
    pricing: Lenient[_Pricing] = None
    top_provider: Lenient[_TopProvider] = None
    reasoning: Lenient[_Reasoning] = None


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
    base_url = "https://openrouter.ai/api/v1"
    options: ClassVar[dict[str, JsonValue]] = {
        "temperature": 0,
        "max_tokens": MAX_REPLY_TOKENS,
        "response_format": {"type": "json_object"},
        "reasoning": {"effort": EFFORT, "exclude": True},
        # Only companies that apply every option, instead of ignoring one.
        "provider": {"require_parameters": True},
        "plugins": PLUGINS,
    }
    # How they are chosen is in docs/team-guide.md, "Language models". Each maker's together, the
    # strongest first; then the small open models, and the free ones.
    recommended_models = (
        OfferedModel(
            model_id="gpt-6.3-astra",
            model="openai/gpt-6.3-astra",
            label="OpenAI: GPT-6.3 Astra",
            price=ModelPrice.PAID,
        ),
        OfferedModel(
            model_id="gpt-6.2-sol",
            model="openai/gpt-6.2-sol",
            label="OpenAI: GPT-6.2 Sol",
            price=ModelPrice.PAID,
        ),
        OfferedModel(
            model_id="gpt-6-luna",
            model="openai/gpt-6-luna",
            label="OpenAI: GPT-6 Luna",
            price=ModelPrice.PAID,
        ),
        OfferedModel(
            model_id="claude-opus-5.6",
            model="anthropic/claude-opus-5.6",
            label="Anthropic: Claude Opus 5.6",
            price=ModelPrice.PAID,
        ),
        OfferedModel(
            model_id="claude-sonnet-5.6",
            model="anthropic/claude-sonnet-5.6",
            label="Anthropic: Claude Sonnet 5.6",
            price=ModelPrice.PAID,
        ),
        OfferedModel(
            model_id="claude-haiku-5.5",
            model="anthropic/claude-haiku-5.5",
            label="Anthropic: Claude Haiku 5.5",
            price=ModelPrice.PAID,
        ),
        OfferedModel(
            model_id="gemini-4-carbon",
            model="google/gemini-4-carbon",
            label="Google: Gemini 4 Carbon",
            price=ModelPrice.PAID,
        ),
        OfferedModel(
            model_id="gemini-helium",
            model="google/gemini-helium",
            label="Google: Gemini Helium",
            price=ModelPrice.PAID,
        ),
        OfferedModel(
            model_id="gemini-3.5-flash-lite",
            model="google/gemini-3.5-flash-lite",
            label="Google: Gemini 3.5 Flash Lite",
            price=ModelPrice.PAID,
        ),
        OfferedModel(
            model_id="grok-4.7",
            model="x-ai/grok-4.7",
            label="SpaceXSI: Grok 4.7",
            price=ModelPrice.PAID,
        ),
        OfferedModel(
            model_id="muse-wonder",
            model="meta/muse-wonder",
            label="Meta: Muse Wonder",
            price=ModelPrice.PAID,
        ),
        OfferedModel(
            model_id="mistral-large-4",
            model="mistralai/mistral-large-4-0",
            label="Mistral: Mistral Large 4",
            price=ModelPrice.PAID,
        ),
        OfferedModel(
            model_id="deepseek-v4.1-flash-1214",
            model="deepseek/deepseek-v4.1-flash-1214",
            label="DeepSeek: DeepSeek V4.1 Flash 1214",
            price=ModelPrice.PAID,
        ),
        OfferedModel(
            model_id="qwen4-max",
            model="qwen/qwen4-max",
            label="Qwen: Qwen4 Max",
            price=ModelPrice.PAID,
        ),
        OfferedModel(
            model_id="gpt-oss-120b",
            model="openai/gpt-oss-120b",
            label="OpenAI: GPT-OSS 120B",
            price=ModelPrice.PAID,
            is_tested=True,
        ),
        OfferedModel(
            model_id="gpt-oss-20b",
            model="openai/gpt-oss-20b",
            label="OpenAI: GPT-OSS 20B",
            price=ModelPrice.PAID,
            is_tested=True,
        ),
        OfferedModel(
            model_id="glm-5.3",
            model="z-ai/glm-5.3:free",
            label="Z.ai: GLM 5.3 (free)",
            price=ModelPrice.FREE,
            free_plan=FREE_PLAN,
            is_tested=True,
        ),
        OfferedModel(
            model_id="gemma-4-31b",
            model="google/gemma-4-31b-it:free",
            label="Google: Gemma 4 31B (free)",
            price=ModelPrice.FREE,
            free_plan=FREE_PLAN,
        ),
    )
    # openrouter.ai/docs/api_reference/errors-and-debugging, "Retry-After header".
    account_limit_header = "x-ratelimit-reset"
    no_host_message = (
        "No company that OpenRouter works with can run this model now with the run's settings. "
        "OpenRouter may have stopped offering the model, or the privacy settings of your "
        "OpenRouter account may leave out every company that runs it. Check them, try again "
        "later, or start a run with another model."
    )

    def __init__(self, transport: httpx.BaseTransport | None = None) -> None:
        super().__init__(transport)
        self._models: dict[str, _Model] = {}
        self._models_read_at = 0.0
        self._abilities_unknown_until = 0.0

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
        """See ``LLMProvider.list_models``. The list is public, so no key is sent."""
        return [
            ListedModel(
                model=model,
                label=clean_label(item.name, model),
                price=self.price_of(model),
                context_tokens=item.context_length,
                max_prompt_tokens=item.context_length - MAX_REPLY_TOKENS,
                input_price=_highest_price(item.pricing, "prompt"),
                output_price=_highest_price(item.pricing, "completion"),
            )
            for model, item in self._usable_models().items()
            if item.context_length
            and item.pricing
            and item.pricing.prompt is not None
            and item.pricing.completion is not None
        ]

    @override
    def abilities(self, model: str) -> ModelAbilities:
        """See ``LLMProvider.abilities``. Read from the model's entry in OpenRouter's list."""
        if not self._models and clock.monotonic() < self._abilities_unknown_until:
            raise LLMUnavailableError(f"{self.label} did not report its models.")
        try:
            item = self._usable_models().get(model)
        except LLMRequestError:
            self._abilities_unknown_until = clock.monotonic() + FAILED_READ_KEPT_FOR
            raise
        if item is None:
            raise LLMRequestError(self.no_host_message)
        levels = {
            level: tokens for level, tokens in REPLY_TOKENS.items() if _can_reason(item, level)
        }
        longest_reply = max(levels.values(), default=MAX_REPLY_TOKENS)
        return ModelAbilities(
            reasoning=levels,
            max_prompt_tokens=item.context_length - longest_reply if item.context_length else None,
        )

    @override
    def request_options(
        self, model: str, reasoning: ReasoningLevel | None = None
    ) -> dict[str, JsonValue]:
        """See ``LLMProvider.request_options``. Leaves out what the model does not take."""
        item = self._usable_models().get(model)
        if item is None:
            raise LLMRequestError(self.no_host_message)
        refused = OPTIONAL_PARAMETERS - (item.supported_parameters or frozenset())
        options = {name: value for name, value in self.options.items() if name not in refused}
        efforts = item.reasoning.supported_efforts if item.reasoning else None
        if "reasoning" in options and EFFORT not in (efforts or ()):
            # The model's own default effort.
            options["reasoning"] = {"exclude": True}
        if reasoning is not None:
            options["reasoning"] = {"effort": reasoning.value, "exclude": True}
            options["max_tokens"] = REPLY_TOKENS[reasoning]
        return options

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
        """See ``LLMProvider.complete``.

        The options of a run from before ``PLUGINS`` was among them do not turn the search off.
        """
        return super().complete(
            model=model,
            system=system,
            user=user,
            options={**options, "plugins": PLUGINS},
            api_key=api_key,
        )

    def _usable_models(self) -> dict[str, _Model]:
        """Return the models a run could use, by name, as read up to ``MODELS_MAX_AGE`` ago.

        An older copy serves while OpenRouter does not answer: it decides only what users see and
        may choose, and which options a model takes.

        Raises:
            LLMRequestError: the list was never read, and cannot be read now.
        """
        if self._models and clock.monotonic() - self._models_read_at < MODELS_MAX_AGE:
            return self._models
        try:
            models = self._read_models()
        except LLMRequestError as error:
            if not self._models:
                raise
            logger.warning("An old copy of OpenRouter's models is used: %s", error.message)
        else:
            self._models = models
        self._models_read_at = clock.monotonic()
        return self._models

    def _read_models(self) -> dict[str, _Model]:
        content = self._get("/models", None, LIST_SECONDS, "its models")
        try:
            entries = RawList.model_validate_json(content).data
        except ValidationError:
            # Not chained: the validation error quotes the reply.
            entries = []
        if not entries:
            raise LLMUnavailableError(f"{self.label} did not report its models.")
        models = map(_Model.model_validate, entries)
        return {item.id: item for item in models if is_model_name(item.id) and _is_usable(item)}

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


def _is_usable(item: _Model) -> bool:
    """Whether a run can ask the model: text only, JSON replies, and one fixed model."""
    kinds = item.architecture or _Architecture()
    replies = item.top_provider or _TopProvider()
    return (
        "text" in kinds.input_modalities
        and kinds.output_modalities == ["text"]
        and (item.supported_parameters or frozenset()) >= REQUIRED_PARAMETERS
        and (replies.max_completion_tokens or MAX_REPLY_TOKENS) >= MAX_REPLY_TOKENS
        and not item.id.startswith(ROUTER_PREFIXES)
        and not item.id.endswith(BATCH_SUFFIX)
        and not _acts_by_itself(item)
    )


def _can_reason(item: _Model, level: ReasoningLevel) -> bool:
    """Whether the model takes the level, and has room for its reasoning and reply."""
    if "reasoning" not in (item.supported_parameters or ()):
        return False
    if item.reasoning is None or level not in (item.reasoning.supported_efforts or ()):
        return False
    if level is ReasoningLevel.LOW:
        # Every run asks for it, and _is_usable already checked its room.
        return True
    tokens = REPLY_TOKENS[level]
    most = (item.top_provider or _TopProvider()).max_completion_tokens
    # Half of the context at most: the other half is then enough for a prompt of the usual length.
    return tokens <= (most or tokens) and 2 * tokens <= (item.context_length or 0)


def _acts_by_itself(item: _Model) -> bool:
    """Whether the model searches the web or runs agents without being given a tool.

    No field says it, so this takes the signs of it. A model that only accepts tools, or a search
    that the request must turn on, is fine, since requests give neither.
    """
    searches = bool(item.pricing and item.pricing.web_search)
    takes_tools = "tools" in (item.supported_parameters or ())
    return any(mark in item.id for mark in SELF_ACTING_MARKS) or (searches and not takes_tools)


def _highest_price(pricing: _Pricing, kind: Literal["prompt", "completion"]) -> float:
    """Return the price of a million tokens at the most expensive hour.

    A run may last for hours, so nobody is told less than they may pay. The prices of long prompts
    are left out: they start at 32,000 tokens, above what an analysis sends.
    """
    hourly = [item for item in pricing.overrides or [] if item and item.min_prompt_tokens is None]
    highest = max(getattr(item, kind) or 0 for item in [pricing, *hourly])
    # Rounded, or 0.0000001 would become 0.09999999999999999.
    return round(highest * 1_000_000, 6)


def _parse[T: BaseModel](model: type[T], value: Any) -> T | None:
    """Return the value as the model, or None: one field of a new form hides only itself."""
    try:
        return model.model_validate(value)
    except ValidationError:
        return None
