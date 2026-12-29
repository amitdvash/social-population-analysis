import math
from hashlib import sha256
from uuid import uuid4

from pydantic import SecretStr

from src.clients import redis as redis_client
from src.clients.llm.types import FreePlanLimits

# Seconds. One more than the provider's minute: requests do not all take the same time to
# reach it, so two that left a minute apart can arrive closer.
WINDOW = 61
# How long one answer's "this account is not on the free plan" is believed, so an account that
# goes back to the free plan is limited again.
PAID_PLAN_KEPT_FOR = 3600

# Reserves the first moment at which one more request keeps every WINDOW under the limits, and
# returns the seconds until then. Reservations are first come, first served, so a run cannot
# push another one back. Redis runs a script as one step, so two workers never get one place.
_RESERVE = """
local now, tokens, max_wait = tonumber(ARGV[1]), tonumber(ARGV[2]), tonumber(ARGV[3])
local max_requests, max_tokens = tonumber(ARGV[4]), tonumber(ARGV[5])
local window = tonumber(ARGV[6])
local start = math.max(now, tonumber(redis.call('GET', KEYS[2]) or '0'))
local is_limited = max_requests > 0 and redis.call('EXISTS', KEYS[3]) == 0
if is_limited then
    redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', now - window)
    local slots = redis.call('ZRANGE', KEYS[1], 0, -1, 'WITHSCORES')
    local used_requests, used_tokens = #slots / 2, 0
    for i = 1, #slots, 2 do
        used_tokens = used_tokens + tonumber(string.match(slots[i], ':(%d+)$'))
        start = math.max(start, tonumber(slots[i + 1]))
    end
    for i = 1, #slots, 2 do
        local expires = tonumber(slots[i + 1]) + window
        local is_full = used_requests + 1 > max_requests or used_tokens + tokens > max_tokens
        if expires > start and not is_full then break end
        start = math.max(start, expires)
        used_requests = used_requests - 1
        used_tokens = used_tokens - tonumber(string.match(slots[i], ':(%d+)$'))
    end
end
local wait = start - now
if is_limited and wait <= max_wait then
    redis.call('ZADD', KEYS[1], string.format('%.3f', start), ARGV[7] .. ':' .. ARGV[2])
    redis.call('EXPIRE', KEYS[1], math.ceil(wait + window))
end
return string.format('%.3f', wait)
"""


# Two requests may be refused at once, so a shorter pause never cuts a longer one.
_PAUSE = """
if tonumber(ARGV[1]) > tonumber(redis.call('GET', KEYS[1]) or '0') then
    redis.call('SET', KEYS[1], ARGV[1], 'EX', ARGV[2])
end
"""


def redis_name(provider: str, api_key: SecretStr) -> str:
    """Return the prefix of everything kept in Redis about this key: a hash, never the key."""
    digest = sha256(f"{provider}:{api_key.get_secret_value()}".encode()).hexdigest()
    return f"llm-limit:{digest}"


class KeyRateLimiter:
    """Shares one API key's per-minute limits between every run that uses the key.

    The state is in Redis, under a hash of the key, never the key itself. Every method takes
    the time from the caller, in seconds since the epoch: all workers run on one machine.
    """

    def __init__(self, provider: str, api_key: SecretStr, limits: FreePlanLimits | None) -> None:
        name = redis_name(provider, api_key)
        self._slots = f"{name}:slots"
        self._paused_until = f"{name}:paused-until"
        self._paid_plan = f"{name}:paid-plan"
        self._limits = limits

    def reserve(self, now: float, tokens: int, max_wait: float) -> float:
        """Reserve the next place for a request and return the seconds to wait for it.

        Reserves nothing when the wait is longer than ``max_wait``.
        """
        limits = self._limits
        # Without a limit on tokens every request counts as 0 of them, which always fits.
        max_tokens = (limits.tokens_per_minute if limits else None) or 0
        script = redis_client.get_redis().register_script(_RESERVE)
        wait = script(
            keys=[self._slots, self._paused_until, self._paid_plan],
            args=[
                now,
                # A request over the whole limit can only go alone; the provider then decides.
                min(tokens, max_tokens),
                max_wait,
                limits.requests_per_minute if limits else 0,
                max_tokens,
                WINDOW,
                uuid4().hex,
            ],
        )
        return float(wait)

    def pause(self, now: float, seconds: float) -> None:
        """Hold back the next requests of every run on this key, after the provider said so."""
        script = redis_client.get_redis().register_script(_PAUSE)
        script(keys=[self._paused_until], args=[f"{now + seconds:.3f}", math.ceil(seconds) + 1])

    def is_limited(self) -> bool:
        """Return whether the account is held to the free plan's limits."""
        return self._limits is not None and not redis_client.get_redis().exists(self._paid_plan)

    def record_paid_plan(self) -> None:
        """Stop applying the free plan's limits: the provider reported higher ones."""
        redis_client.get_redis().set(self._paid_plan, 1, ex=PAID_PLAN_KEPT_FOR)
