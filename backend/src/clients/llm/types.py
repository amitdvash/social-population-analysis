from dataclasses import dataclass
from enum import StrEnum
from typing import NamedTuple


class LLMReply(NamedTuple):
    """A model's reply, and the model name the provider reported, if it did."""

    text: str
    model_reported: str | None


class ModelPrice(StrEnum):
    """What a run on the model costs the user."""

    FREE = "free"
    PAID = "paid"
    # The user's account at the provider decides: free up to a daily limit, or paid.
    FREE_UP_TO_DAILY_LIMIT = "free_up_to_daily_limit"


@dataclass(frozen=True)
class FreePlanLimits:
    """What a provider allows one free account, as its documentation reports it."""

    requests_per_minute: int
    requests_per_day: int
    # Of the prompt and the reply together, like tokens_per_day. None: not limited.
    tokens_per_minute: int | None = None
    tokens_per_day: int | None = None


@dataclass(frozen=True)
class RecommendedModel:
    """A model a provider offers on every installation that allows the provider."""

    # Names the weights: the same at every provider that serves this model, so runs on it can
    # be compared.
    model_id: str
    # The provider's own name for it.
    model: str
    label: str
    price: ModelPrice
    # None when it is not free, or its use is not limited.
    free_plan: FreePlanLimits | None = None
