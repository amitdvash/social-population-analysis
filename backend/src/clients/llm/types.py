from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import NamedTuple

# Fewer than English text has, so the estimate of a prompt's tokens is rather too high.
BYTES_PER_TOKEN = 3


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


class ReasoningLevel(StrEnum):
    """How much a model may reason before it replies."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


@dataclass(frozen=True)
class ModelAbilities:
    """What a run may choose on a model; the defaults leave only what a run without choices does."""

    # The levels a request may ask for, lowest first, each with the most tokens that the reasoning
    # and the reply may take together. Empty: the provider or the model decides.
    reasoning: Mapping[ReasoningLevel, int] = field(default_factory=dict)
    # What a prompt may take with any of these levels; None: no longer than today's.
    max_prompt_tokens: int | None = None


@dataclass(frozen=True)
class FreePlanLimits:
    """What a provider allows one free account, as its documentation reports it."""

    requests_per_minute: int
    # None: not known, so users are not told one.
    requests_per_day: int | None = None
    # Of the prompt and the reply together, like tokens_per_day. None: not limited.
    tokens_per_minute: int | None = None
    tokens_per_day: int | None = None
    # Set when tokens_per_minute is a guess: only an account with more than this is surely paid.
    most_free_tokens_per_minute: int | None = None


@dataclass(frozen=True)
class OfferedModel:
    """A model users can choose: one on for everyone, a local one, or one a user turned on."""

    # Names the weights: the same at every provider that serves this model, so runs on it can
    # be compared.
    model_id: str
    # The provider's own name for it.
    model: str
    label: str
    price: ModelPrice
    # None when it is not free, or its use is not limited.
    free_plan: FreePlanLimits | None = None
    # Whether we ran a questionnaire on these weights, at any provider, or the installation chose
    # it. Of another one it is not known whether it returns the format a run needs, or how good
    # its scores are.
    is_tested: bool = False


@dataclass(frozen=True)
class ListedModel:
    """A model in a provider's current list that a run could use, so a user may turn it on."""

    # The provider's own name for it.
    model: str
    label: str
    price: ModelPrice
    context_tokens: int
    # What the longest prompt may take of the context, with room left for the reply.
    max_prompt_tokens: int
    # In USD for a million tokens, as the provider lists them; None when it does not.
    input_price: float | None = None
    output_price: float | None = None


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
