from typing import ClassVar

from pydantic import JsonValue

from src.clients.llm.openai_compatible import MAX_REPLY_TOKENS, OpenAICompatibleProvider
from src.clients.llm.types import ModelPrice, RecommendedModel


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
            # The first alone still allows one that stores them and does not train. Neither
            # excludes "Safety Retention" companies, which may keep them to prevent abuse: only
            # the user's account setting does, so Settings and docs/deployment.md advise it.
            "data_collection": "deny",
            "zdr": True,
            # Only companies that apply every option above, instead of ignoring one.
            "require_parameters": True,
        },
    }
    recommended_models = (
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
    no_host_message = (
        "No company that OpenRouter works with can run this model now under the platform's rules: "
        "it must not train on the posts or routinely store them, and must support the run's "
        "settings. "
        "Check the privacy settings of your OpenRouter account, try again later, or start a "
        "run with another model."
    )
