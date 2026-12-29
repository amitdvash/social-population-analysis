from concurrent.futures import ThreadPoolExecutor

import fakeredis
import pytest
from pydantic import SecretStr

from src.clients.llm.rate_limit import WINDOW, KeyRateLimiter
from src.clients.llm.types import FreePlanLimits

pytestmark = pytest.mark.usefixtures("redis_server")

LIMITS = FreePlanLimits(
    requests_per_minute=10, tokens_per_minute=8_000, requests_per_day=100, tokens_per_day=200_000
)
NOW = 1_800_000_000.0
KEY = "gsk-secret-key-0123456789"


def limiter(key: str = KEY, limits: FreePlanLimits | None = LIMITS) -> KeyRateLimiter:
    return KeyRateLimiter("Groq", SecretStr(key), limits)


def assert_within_limits(sent: list[tuple[float, int]]) -> None:
    for start, _ in sent:
        minute = [tokens for at, tokens in sent if start <= at < start + 60]
        assert len(minute) <= LIMITS.requests_per_minute
        assert sum(minute) <= LIMITS.tokens_per_minute


@pytest.mark.parametrize(("tokens", "requests_a_minute"), [(300, 10), (3_500, 2), (7_500, 1)])
def test_two_runs_on_one_key_stay_under_its_limits_and_take_turns(
    tokens: int, requests_a_minute: int
) -> None:
    clocks = {"a": NOW, "b": NOW}
    runs = {name: limiter() for name in clocks}
    sent: list[tuple[float, int]] = []
    waits: list[float] = []
    senders: list[str] = []

    for _ in range(40):
        name = min(clocks, key=lambda run: clocks[run])
        wait = runs[name].reserve(clocks[name], tokens, max_wait=2 * WINDOW)
        waits.append(wait)
        senders.append(name)
        sent.append((clocks[name] + wait, tokens))
        clocks[name] += wait + 2

    assert_within_limits(sent)
    # Neither run ever has to wait longer than a call may, so none fails because of the other.
    assert max(waits) <= 2 * WINDOW
    assert senders.count("a") == senders.count("b")
    minutes = (max(at for at, _ in sent) - NOW) / WINDOW
    assert len(sent) / requests_a_minute == pytest.approx(minutes, abs=1.1)


def test_workers_that_ask_at_the_same_moment_get_different_places() -> None:
    with ThreadPoolExecutor(8) as workers:
        waits = list(workers.map(lambda _: limiter().reserve(NOW, 100, max_wait=1_000), range(30)))

    assert sorted(waits) == [0.0] * 10 + [float(WINDOW)] * 10 + [2.0 * WINDOW] * 10


def test_a_wait_that_is_too_long_reserves_nothing() -> None:
    limiter().reserve(NOW, 8_000, max_wait=0)

    assert limiter().reserve(NOW, 8_000, max_wait=10) == WINDOW
    assert limiter().reserve(NOW, 8_000, max_wait=100) == WINDOW


def test_a_request_over_the_whole_limit_goes_alone() -> None:
    assert limiter().reserve(NOW, 50_000, max_wait=100) == 0
    assert limiter().reserve(NOW, 100, max_wait=100) == WINDOW


def test_other_keys_do_not_wait() -> None:
    limiter().reserve(NOW, 8_000, max_wait=0)

    assert limiter("another-key").reserve(NOW, 8_000, max_wait=0) == 0


@pytest.mark.parametrize("limits", [LIMITS, None])
def test_a_pause_holds_back_every_run_on_the_key(limits: FreePlanLimits | None) -> None:
    limiter(limits=limits).pause(NOW, 20)

    assert limiter(limits=limits).reserve(NOW + 5, 100, max_wait=100) == 15


def test_a_shorter_pause_does_not_cut_a_longer_one() -> None:
    limiter().pause(NOW, 60)
    limiter().pause(NOW + 1, 5)
    assert limiter().reserve(NOW + 2, 100, max_wait=100) == 58

    limiter().pause(NOW + 3, 90)
    assert limiter().reserve(NOW + 3, 100, max_wait=100) == 90


def test_an_account_is_limited_until_it_is_recorded_as_paid() -> None:
    assert limiter().is_limited()
    assert not limiter(limits=None).is_limited()

    limiter().record_paid_plan()

    assert not limiter().is_limited()
    assert limiter("another-key").is_limited()


def test_a_paid_plan_is_not_held_to_the_free_plans_limits() -> None:
    limiter().record_paid_plan()

    assert [limiter().reserve(NOW, 8_000, max_wait=0) for _ in range(20)] == [0] * 20


def test_redis_never_gets_the_key(redis_server: fakeredis.FakeServer) -> None:
    limiter().reserve(NOW, 100, max_wait=0)
    limiter().pause(NOW, 20)
    limiter().record_paid_plan()

    redis = fakeredis.FakeRedis(server=redis_server)
    names = redis.keys()
    assert len(names) == 3
    assert all(KEY.encode() not in name for name in names)
    # Nothing stays behind once the key is no longer used.
    assert all(redis.ttl(name) > 0 for name in names)
