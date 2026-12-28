from typing import ClassVar

from pydantic import JsonValue

from src.clients.llm.openai_compatible import OpenAICompatibleProvider
from src.clients.llm.types import FreePlanLimits, ModelPrice, RecommendedModel

# Of the reasoning and the reply together. More than Groq gets, whose free plan limits tokens:
# GLM always reasons, and a reply that is cut off is lost. Not much more, because a reply that
# takes over REQUEST_SECONDS is lost too.
MAX_REPLY_TOKENS = 4096
# What openrouter.ai/docs/api/reference/limits allows an account that bought under 10 credits,
# over all its ":free" models, read on 28/12/2026. With more it is 1,000 a day.
FREE_PLAN = FreePlanLimits(requests_per_minute=20, requests_per_day=50)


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
