import logging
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

from src.clients.llm.exceptions import LLMKeyRejectedError, LLMUnavailableError
from src.clients.llm.openai_compatible import OpenAICompatibleProvider
from src.clients.llm.types import (
    FreePlanLimits,
    LLMUsage,
    ModelPrice,
    Quota,
    QuotaUnit,
    RecommendedModel,
)

logger = logging.getLogger(__name__)

# Of the reasoning and the reply together. More than Groq gets, whose free plan limits tokens:
# GLM always reasons, and a reply that is cut off is lost. Not much more, because a reply that
# takes over REQUEST_SECONDS is lost too.
MAX_REPLY_TOKENS = 4096
# What openrouter.ai/docs/api/reference/limits allows an account that bought under 10 credits,
# over all its ":free" models, read on 28/12/2026. With more it is 1,000 a day.
FREE_PLAN = FreePlanLimits(requests_per_minute=20, requests_per_day=50)
# In all, for the account's usage: a page waits for it.
USAGE_SECONDS = 4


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
        "reasoning": {"effort": "low", "exclude": True},
        "provider": {
            # Only companies that do not train on the posts and do not routinely store them.
            # The first alone still allows one that stores them and does not train.
            "data_collection": "deny",
            "zdr": True,
            # Neither excludes "Safety Retention" companies, which may keep posts to prevent
            # abuse, so this names every company allowed: the ones without it for the models
            # below, in openrouter.ai/api/v1/endpoints/zdr on 28/12/2026. If one of them starts
            # keeping posts that way, only the user's account setting excludes it, so Settings
            # and docs/deployment.md advise it.
            "only": [
                "baseten",
                "cerebras",
                "coreweave",
                "crusoe",
                "decart",
                "deepinfra",
                "groq",
                "near-ai",
                "parasail",
                "primeintellect",
            ],
            # Only companies that apply every option above, instead of ignoring one.
            "require_parameters": True,
        },
    }
    recommended_models = (
        # On 28/12/2026 the only free text model in openrouter.ai/api/v1/endpoints/zdr that
        # takes every option above. Its one company may leave that list at any time, and runs
        # then stop with no_host_message.
        RecommendedModel(
            model_id="glm-5.3",
            model="z-ai/glm-5.3:free",
            label="GLM 5.3",
            price=ModelPrice.FREE,
            free_plan=FREE_PLAN,
        ),
        RecommendedModel(
            model_id="gpt-oss-120b",
            model="openai/gpt-oss-120b",
            label="GPT-OSS 120B",
            price=ModelPrice.PAID,
        ),
        RecommendedModel(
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
        "it must not train on the posts or routinely store them, and must support the run's "
        "settings. "
        "Check the privacy settings of your OpenRouter account, try again later, or start a "
        "run with another model."
    )

    @override
    def usage(self, api_key: SecretStr) -> LLMUsage:
        """See ``LLMProvider.usage``. Read live from openrouter.ai/docs/api/reference/limits."""
        response, content = self._request("GET", "/key", api_key, USAGE_SECONDS)
        if response.status_code == httpx.codes.UNAUTHORIZED:
            raise LLMKeyRejectedError(self.label)
        if not response.is_success:
            logger.warning("%s answered %s when asked for usage", self.label, response.status_code)
            raise LLMUnavailableError(f"{self.label} did not report your usage.")
        try:
            info = _KeyReply.model_validate_json(content).data
        except ValidationError:
            # The validation error quotes the reply, so it goes no further.
            info = {}
        is_free = info.get("is_free_tier")
        return LLMUsage(
            quotas=tuple(
                quota for quota in (self._free_quota(info), self._paid_quota(info)) if quota
            ),
            is_paid=not is_free if isinstance(is_free, bool) else None,
        )

    def _free_quota(self, info: dict[str, Any]) -> Quota | None:
        requests = _parse(_FreeRequests, info.get("free_model_daily_requests"))
        if requests is None:
            return None
        tomorrow = datetime.now(UTC).date() + timedelta(days=1)
        return Quota(
            models=self._models(ModelPrice.FREE),
            unit=QuotaUnit.DAILY_REQUESTS,
            limit=requests.limit,
            remaining=max(requests.remaining, 0),
            resets_at=datetime.combine(tomorrow, time(), UTC),
        )

    def _paid_quota(self, info: dict[str, Any]) -> Quota | None:
        # Null says that nothing limits the key; a missing field says nothing.
        if "effective_budget" not in info:
            return None
        models = self._models(ModelPrice.PAID)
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

    def _models(self, price: ModelPrice) -> tuple[str, ...]:
        return tuple(item.model for item in self.recommended_models if item.price is price)


def _parse[T: BaseModel](model: type[T], value: Any) -> T | None:
    """Return the value as the model, or None: one field of a new form hides only itself."""
    try:
        return model.model_validate(value)
    except ValidationError:
        return None
