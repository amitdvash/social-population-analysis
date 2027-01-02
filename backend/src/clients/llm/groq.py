from typing import Any, ClassVar, override

from pydantic import BaseModel, JsonValue, SecretStr, ValidationError

from src.clients.llm.exceptions import LLMKeyMissingError, LLMUnavailableError
from src.clients.llm.listed import RawList, TokenCount, is_model_name
from src.clients.llm.openai_compatible import (
    LIST_SECONDS,
    MAX_REPLY_TOKENS,
    OpenAICompatibleProvider,
)
from src.clients.llm.types import (
    FreePlanLimits,
    ListedModel,
    ModelAbilities,
    ModelPrice,
    OfferedModel,
    ReasoningLevel,
)

# The limits of each recommended model at console.groq.com/docs/rate-limits, read on
# 28/12/2026. Groq counts them per model, and here a key's models share them.
FREE_PLAN = FreePlanLimits(
    requests_per_minute=10,
    requests_per_day=100,
    tokens_per_minute=8_000,
    tokens_per_day=200_000,
)
# For a model whose limits Groq's list does not give: the same per minute, so that a run does not
# send many requests at once, and nothing a user could take for its daily limit.
UNKNOWN_FREE_PLAN = FreePlanLimits(
    requests_per_minute=FREE_PLAN.requests_per_minute,
    tokens_per_minute=FREE_PLAN.tokens_per_minute,
    # The highest free limit of any model on that page was 15,000 on 28/12/2026, and the limits of
    # paid accounts are in the hundreds of thousands. In between, the account stays limited.
    most_free_tokens_per_minute=60_000,
)
# Groq's own names are of systems that search the web and run code by themselves
# (console.groq.com/docs/compound); the models have their makers' names.
SELF_ACTING_MARKS = ("groq/", "compound")
# What not every model takes; Groq answers 400 to one that does not.
REASONING_OPTIONS = {"reasoning_effort", "include_reasoning"}


class _Model(BaseModel):
    id: Any = None
    active: Any = None
    context_window: TokenCount = None
    max_completion_tokens: TokenCount = None


class GroqProvider(OpenAICompatibleProvider):
    """Open models on Groq's own hardware, with a free plan (console.groq.com/docs)."""

    label = "Groq"
    base_url = "https://api.groq.com/openai/v1"
    options: ClassVar[dict[str, JsonValue]] = {
        "temperature": 0,
        "max_completion_tokens": MAX_REPLY_TOKENS,
        "response_format": {"type": "json_object"},
        "reasoning_effort": "low",
        "include_reasoning": False,
    }
    recommended_models = (
        OfferedModel(
            model_id="gpt-oss-120b",
            model="openai/gpt-oss-120b",
            label="OpenAI: GPT-OSS 120B",
            price=ModelPrice.FREE_UP_TO_DAILY_LIMIT,
            free_plan=FREE_PLAN,
            is_tested=True,
        ),
        OfferedModel(
            model_id="gpt-oss-20b",
            model="openai/gpt-oss-20b",
            label="OpenAI: GPT-OSS 20B",
            price=ModelPrice.FREE_UP_TO_DAILY_LIMIT,
            free_plan=FREE_PLAN,
            is_tested=True,
        ),
    )
    tokens_per_minute_header = "x-ratelimit-limit-tokens"
    # The tokens left today are in no header: the -tokens ones count a minute.
    reports_daily_requests = True

    @override
    @classmethod
    def price_of(cls, model: str) -> ModelPrice:
        return ModelPrice.FREE_UP_TO_DAILY_LIMIT

    @override
    @classmethod
    def free_plan_of(cls, model: str) -> FreePlanLimits | None:
        return super().free_plan_of(model) or UNKNOWN_FREE_PLAN

    @override
    def list_models(self, api_key: SecretStr | None) -> list[ListedModel]:
        """See ``LLMProvider.list_models``.

        Groq's list has no prices, and does not say which model can chat or return JSON: a
        run on one that cannot fails, and says so.
        """
        if api_key is None:
            raise LLMKeyMissingError(self.label)
        content = self._get("/models", api_key, LIST_SECONDS, "its models")
        try:
            entries = RawList.model_validate_json(content).data
        except ValidationError:
            # Not chained: the validation error quotes the reply.
            entries = []
        if not entries:
            raise LLMUnavailableError(f"{self.label} did not report its models.")
        return [
            ListedModel(
                model=item.id,
                label=item.id,
                price=self.price_of(item.id),
                context_tokens=item.context_window,
                max_prompt_tokens=item.context_window - MAX_REPLY_TOKENS,
            )
            for item in map(_Model.model_validate, entries)
            if is_model_name(item.id)
            and item.active is not False
            and item.context_window
            and (item.max_completion_tokens or MAX_REPLY_TOKENS) >= MAX_REPLY_TOKENS
            and not any(mark in item.id for mark in SELF_ACTING_MARKS)
        ]

    @override
    def abilities(self, model: str) -> ModelAbilities:
        """See ``LLMProvider.abilities``.

        Only what every run asks for: more would not fit in the free plan's tokens a minute.
        """
        if not self._takes_reasoning(model):
            return ModelAbilities()
        return ModelAbilities(reasoning={ReasoningLevel.LOW: MAX_REPLY_TOKENS})

    @override
    def request_options(
        self, model: str, reasoning: ReasoningLevel | None = None
    ) -> dict[str, JsonValue]:
        """See ``LLMProvider.request_options``. A model we do not know gets no reasoning option."""
        is_known = self._takes_reasoning(model)
        return {
            name: value
            for name, value in self.options.items()
            if is_known or name not in REASONING_OPTIONS
        }

    def _takes_reasoning(self, model: str) -> bool:
        return any(item.model == model for item in self.recommended_models)
