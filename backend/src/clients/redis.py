import time
from collections.abc import Iterator
from contextlib import contextmanager
from functools import cache
from uuid import uuid4

from redis import Redis
from rq import Queue

from src.config import settings

# Without limits, enqueueing to an unreachable host waits for the OS TCP timeout, and to
# a Redis that accepts connections but does not answer (still loading its AOF) waits
# forever, instead of failing the request with 503.
TIMEOUT_SECONDS = 5

# Seconds between two tries for a slot.
SLOT_RETRY_EVERY = 0.1
# In one step, so two workers never take the last slot together. The holders are in a sorted set,
# by the time each one's slot expires. Redis's clock, which all workers share.
TAKE_SLOT = """
local now = redis.call('TIME')[1]
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', now)
if redis.call('ZCARD', KEYS[1]) >= tonumber(ARGV[2]) then return 0 end
redis.call('ZADD', KEYS[1], now + ARGV[3], ARGV[1])
return 1
"""


@cache
def get_redis() -> Redis:
    """Return the process's Redis client; it connects on first use, not here."""
    return Redis.from_url(
        settings.redis_url, socket_connect_timeout=TIMEOUT_SECONDS, socket_timeout=TIMEOUT_SECONDS
    )


def get_queue(name: str) -> Queue:
    """Return the RQ queue with this name."""
    return Queue(name, connection=get_redis())


@contextmanager
def take_slot(name: str, slots: int, expires_after: int) -> Iterator[None]:
    """Wait for one of a few slots shared by every worker, and hold it inside the ``with`` block.

    ``expires_after`` is in seconds and frees the slot of a worker that died holding it.
    """
    redis = get_redis()
    key, holder = f"slots:{name}", uuid4().hex
    while not redis.eval(TAKE_SLOT, 1, key, holder, slots, expires_after):
        time.sleep(SLOT_RETRY_EVERY)
    try:
        yield
    finally:
        redis.zrem(key, holder)
