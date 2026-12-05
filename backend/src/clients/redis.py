from functools import cache

from redis import Redis
from rq import Queue

from src.config import settings

# Without limits, enqueueing to an unreachable host waits for the OS TCP timeout, and to
# a Redis that accepts connections but does not answer (still loading its AOF) waits
# forever, instead of failing the request with 503.
TIMEOUT_SECONDS = 5


@cache
def get_redis() -> Redis:
    """Return the process's Redis client; it connects on first use, not here."""
    return Redis.from_url(
        settings.redis_url, socket_connect_timeout=TIMEOUT_SECONDS, socket_timeout=TIMEOUT_SECONDS
    )


def get_queue(name: str) -> Queue:
    """Return the RQ queue with this name."""
    return Queue(name, connection=get_redis())
