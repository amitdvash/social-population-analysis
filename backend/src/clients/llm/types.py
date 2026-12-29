from dataclasses import dataclass
from datetime import datetime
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


class QuotaUnit(StrEnum):
    """What a quota counts."""

    # Requests in one day, by the provider's own day.
    DAILY_REQUESTS = "daily_requests"
    USD = "usd"


@dataclass(frozen=True)
class Quota:
    """How much of one limit is left on the user's account, as the provider reported it."""

    # The provider's own names of the models that share it.
    models: tuple[str, ...]
    unit: QuotaUnit
    # Both None: the provider says that no limit is set.
    limit: float | None
    remaining: float | None
    # When the whole limit is available again; None when it never is, or there is no limit.
    resets_at: datetime | None = None
    # When an earlier reply gave the numbers; None when they were read just now.
    read_at: datetime | None = None


@dataclass(frozen=True)
class LLMUsage:
    """What a provider reports about the account behind one key.

    A model that no quota covers has an unknown amount left, never a guess.
    """

    quotas: tuple[Quota, ...] = ()
    # Whether the account pays the provider; None when it is not known.
    is_paid: bool | None = None
