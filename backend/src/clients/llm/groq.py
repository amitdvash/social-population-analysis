from typing import ClassVar

from pydantic import JsonValue

from src.clients.llm.openai_compatible import MAX_REPLY_TOKENS, OpenAICompatibleProvider
from src.clients.llm.types import FreePlanLimits, ModelPrice, RecommendedModel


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
        RecommendedModel(
            model_id="gpt-oss-120b",
            model="openai/gpt-oss-120b",
            label="GPT-OSS 120B",
            price=ModelPrice.FREE_UP_TO_DAILY_LIMIT,
        ),
        RecommendedModel(
            model_id="gpt-oss-20b",
            model="openai/gpt-oss-20b",
            label="GPT-OSS 20B",
            price=ModelPrice.FREE_UP_TO_DAILY_LIMIT,
        ),
    )
    # The limits of each recommended model at console.groq.com/docs/rate-limits, read on
    # 28/12/2026. Groq counts them per model, and here a key's models share them.
    free_plan = FreePlanLimits(
        requests_per_minute=10,
        tokens_per_minute=8_000,
        requests_per_day=100,
        tokens_per_day=200_000,
    )
    tokens_per_minute_header = "x-ratelimit-limit-tokens"
