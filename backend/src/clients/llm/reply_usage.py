import logging
import math
import re
from collections.abc import Iterable, Mapping
from datetime import UTC, datetime, timedelta

from pydantic import BaseModel, SecretStr
from redis.exceptions import RedisError

from src.clients import redis as redis_client
from src.clients.llm.exceptions import LLMUnavailableError
from src.clients.llm.rate_limit import redis_name
from src.clients.llm.types import LLMUsage, Quota, QuotaUnit

logger = logging.getLogger(__name__)

# A time such as "2m59.56s", "1h0m3s" or "120ms".
_DURATION = re.compile(
    r"(?:(?P<hours>\d{1,3})h)?(?:(?P<minutes>\d{1,5})m(?!s))?"
    r"(?:(?P<seconds>\d{1,7}(?:\.\d+)?)s)?(?:(?P<milliseconds>\d{1,9}(?:\.\d+)?)ms)?"
)


class _Saved(BaseModel):
    """What one reply said about a model's daily requests, as Redis keeps it."""

    limit: int
    remaining: int
    resets_at: datetime
    read_at: datetime
    is_paid: bool | None


def save_reply_usage(
    provider: str,
    api_key: SecretStr,
    model: str,
    headers: Mapping[str, str],
    is_paid: bool | None,
) -> None:
    """Keep the daily requests that a reply's headers report, until they are full again.

    Without all three numbers nothing is kept. A failure is only logged: the run that got the
    reply does not depend on it.
    """
    limit = headers.get("x-ratelimit-limit-requests", "")
    remaining = headers.get("x-ratelimit-remaining-requests", "")
    resets_in = _duration(headers.get("x-ratelimit-reset-requests", ""))
    if not _is_count(limit) or not _is_count(remaining) or not resets_in:
        return
    now = datetime.now(UTC)
    saved = _Saved(
        limit=int(limit),
        remaining=int(remaining),
        resets_at=now + resets_in,
        read_at=now,
        is_paid=is_paid,
    )
    try:
        redis_client.get_redis().set(
            _name(provider, api_key, model),
            saved.model_dump_json(),
            ex=math.ceil(resets_in.total_seconds()),
        )
    except RedisError as error:
        logger.warning("The %s usage was not saved: %s", provider, type(error).__name__)


def read_reply_usage(provider: str, api_key: SecretStr, models: Iterable[str]) -> LLMUsage:
    """Return what the last replies to this key said about these models.

    Raises:
        LLMUnavailableError: Redis did not answer.
    """
    models = list(models)
    try:
        values = redis_client.get_redis().mget([_name(provider, api_key, item) for item in models])
    except RedisError as exc:
        raise LLMUnavailableError(f"The saved {provider} usage could not be read.") from exc
    saved = {
        model: _Saved.model_validate_json(value)
        for model, value in zip(models, values, strict=True)
        if value is not None
    }
    plans = [
        item.is_paid
        for item in sorted(saved.values(), key=lambda item: item.read_at, reverse=True)
        if item.is_paid is not None
    ]
    return LLMUsage(
        quotas=tuple(
            Quota(
                models=(model,),
                unit=QuotaUnit.DAILY_REQUESTS,
                limit=item.limit,
                remaining=item.remaining,
                resets_at=item.resets_at,
                read_at=item.read_at,
            )
            for model, item in saved.items()
        ),
        is_paid=plans[0] if plans else None,
    )


def _name(provider: str, api_key: SecretStr, model: str) -> str:
    return f"{redis_name(provider, api_key)}:usage:{model}"


def _is_count(value: str) -> bool:
    return re.fullmatch(r"[0-9]{1,12}", value) is not None


def _duration(value: str) -> timedelta | None:
    match = _DURATION.fullmatch(value)
    if match is None:
        return None
    return timedelta(**{unit: float(number or 0) for unit, number in match.groupdict().items()})
