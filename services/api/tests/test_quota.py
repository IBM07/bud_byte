from __future__ import annotations

from datetime import UTC, datetime

import fakeredis
import pytest
from pydantic import SecretStr

from budbyte_api.llm.chains import ChainConfig
from budbyte_api.llm.quota import RedisQuotaGuard
from budbyte_api.llm.types import Usage
from budbyte_api.queue import Lane
from budbyte_api.redis_keys import RedisKeys
from budbyte_api.settings import Settings

KEYS = RedisKeys("t:")
DAY1 = datetime(2026, 3, 1, 10, 0, tzinfo=UTC).timestamp()
DAY2 = datetime(2026, 3, 2, 0, 0, 1, tzinfo=UTC).timestamp()

CHAINS = ChainConfig.model_validate(
    {
        "providers": {
            "groq": {"base_url": "https://g.test/v1", "key": "groq_api_key", "family": "oss"},
            "gemini": {"base_url": "https://m.test/v1", "key": "gemini_api_key", "family": "gem"},
        },
        "chains": {
            "route": {"full": ["groq/a"]},
            "extract": {"full": ["groq/a"]},
            "agent": {"full": ["groq/a", "gemini/b"]},
            "judge": {"full": ["gemini/b"]},
        },
        "daily_limits": {"groq/a": 100, "gemini/b": 100},
    }
)


class Clock:
    def __init__(self, now: float = DAY1) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def redis() -> fakeredis.FakeAsyncRedis:
    return fakeredis.FakeAsyncRedis(decode_responses=True)


@pytest.fixture
def clock() -> Clock:
    return Clock()


def guard(
    redis: fakeredis.FakeAsyncRedis, clock: Clock, providers: set[str] | None = None
) -> RedisQuotaGuard:
    settings = Settings(
        environment="test", user_daily_credits=100, groq_api_key=SecretStr("x"), sentry_dsn=None
    )
    return RedisQuotaGuard(
        redis,
        KEYS,
        CHAINS,
        settings,
        available_providers=providers if providers is not None else {"groq", "gemini"},
        clock=clock,
    )


async def use(
    redis: fakeredis.FakeAsyncRedis, provider: str, model: str, n: int, day: str = "2026-03-01"
) -> None:
    await redis.set(KEYS.model_usage(day, provider, model), n)


async def spend(
    redis: fakeredis.FakeAsyncRedis, user: str, n: int, day: str = "2026-03-01"
) -> None:
    await redis.set(KEYS.user_credits(day, user), n)


async def tier(g: RedisQuotaGuard, lane: Lane = Lane.INTERACTIVE, *, byok: bool = False) -> str:
    return (await g.decide(user_id="u1", lane=lane, task="agent", byok=byok)).tier


async def test_fresh_user_gets_full(redis: fakeredis.FakeAsyncRedis, clock: Clock) -> None:
    assert await tier(guard(redis, clock)) == "full"


async def test_credits_scale_with_headroom(redis: fakeredis.FakeAsyncRedis, clock: Clock) -> None:
    g = guard(redis, clock)
    assert (await g.today("u1", False)).credits_limit == 100  # headroom 1.0
    await use(redis, "groq", "a", 75)  # headroom 0.25 -> scale 0.5
    assert (await g.today("u1", False)).credits_limit == 50
    await use(redis, "groq", "a", 90)  # headroom 0.1 -> scale clamped at 0.2
    assert (await g.today("u1", False)).credits_limit == 20


async def test_ladder_full_small_no_llm(redis: fakeredis.FakeAsyncRedis, clock: Clock) -> None:
    g = guard(redis, clock)
    await use(redis, "groq", "a", 70)  # headroom 0.30 > 0.25 -> full
    assert await tier(g) == "full"
    await use(redis, "groq", "a", 75)  # exactly 0.25 -> small
    assert await tier(g) == "small"
    await use(redis, "groq", "a", 94)  # 0.06 -> small (credits limit 20, used 0)
    assert await tier(g) == "small"
    await use(redis, "groq", "a", 95)  # 0.05 -> no_llm
    decision = await g.decide(user_id="u1", lane=Lane.INTERACTIVE, task="agent", byok=False)
    assert decision.tier == "no_llm"
    assert decision.retry_at == datetime(2026, 3, 2, tzinfo=UTC)


async def test_headroom_uses_worst_step(redis: fakeredis.FakeAsyncRedis, clock: Clock) -> None:
    await use(redis, "gemini", "b", 80)
    assert await tier(guard(redis, clock)) == "small"  # 0.2 headroom


async def test_steps_without_provider_key_are_ignored(
    redis: fakeredis.FakeAsyncRedis, clock: Clock
) -> None:
    await use(redis, "gemini", "b", 100)
    assert await tier(guard(redis, clock, {"groq"})) == "full"


async def test_no_available_provider_does_not_block(
    redis: fakeredis.FakeAsyncRedis, clock: Clock
) -> None:
    assert await tier(guard(redis, clock, set())) == "full"


async def test_credits_exhausted_goes_no_llm_or_queued(
    redis: fakeredis.FakeAsyncRedis, clock: Clock
) -> None:
    g = guard(redis, clock)
    await spend(redis, "u1", 100)
    assert await tier(g) == "no_llm"
    for lane in (Lane.NUDGE, Lane.INGEST, Lane.EVAL):
        assert await tier(g, lane) == "queued"
    decision = await g.decide(user_id="u1", lane=Lane.NUDGE, task="agent", byok=False)
    assert decision.retry_at == datetime(2026, 3, 2, tzinfo=UTC)


async def test_full_decision_has_no_retry_at(redis: fakeredis.FakeAsyncRedis, clock: Clock) -> None:
    d = await guard(redis, clock).decide(
        user_id="u1", lane=Lane.INTERACTIVE, task="agent", byok=False
    )
    assert d.retry_at is None


async def test_eval_lane_needs_more_headroom(redis: fakeredis.FakeAsyncRedis, clock: Clock) -> None:
    g = guard(redis, clock)
    await use(redis, "groq", "a", 65)  # headroom 0.35: full for interactive, small for eval
    assert await tier(g, Lane.INTERACTIVE) == "full"
    assert await tier(g, Lane.EVAL) == "small"
    await use(redis, "groq", "a", 55)  # 0.45 > 0.4
    assert await tier(g, Lane.EVAL) == "full"


async def test_byok_skips_credit_cap(redis: fakeredis.FakeAsyncRedis, clock: Clock) -> None:
    g = guard(redis, clock)
    await spend(redis, "u1", 10_000)
    assert await tier(g, byok=False) == "no_llm"
    assert await tier(g, byok=True) == "full"
    assert (await g.today("u1", True)).byok is True


async def test_byok_is_not_degraded_by_shared_scarcity(
    redis: fakeredis.FakeAsyncRedis, clock: Clock
) -> None:
    g = guard(redis, clock)
    await use(redis, "groq", "a", 99)  # shared headroom ~0.01 -> no_llm for shared users
    assert await tier(g, byok=False) == "no_llm"
    assert await tier(g, byok=True) == "full"


async def test_no_user_is_not_credit_capped(redis: fakeredis.FakeAsyncRedis, clock: Clock) -> None:
    d = await guard(redis, clock).decide(user_id=None, lane=Lane.NUDGE, task="agent", byok=False)
    assert d.tier == "full"


async def test_record_counts_model_and_credits(
    redis: fakeredis.FakeAsyncRedis, clock: Clock
) -> None:
    g = guard(redis, clock)
    await g.record(user_id="u1", provider="groq", model="a", usage=Usage(), byok=False)
    await g.record(user_id="u1", provider="groq", model="a", usage=Usage(), byok=False)
    assert await redis.get(KEYS.model_usage("2026-03-01", "groq", "a")) == "2"
    assert await redis.get(KEYS.user_credits("2026-03-01", "u1")) == "2"
    assert 0 < await redis.ttl(KEYS.user_credits("2026-03-01", "u1")) <= 2 * 86400
    assert 0 < await redis.ttl(KEYS.model_usage("2026-03-01", "groq", "a")) <= 2 * 86400
    assert (await g.today("u1", False)).credits_used == 2


async def test_record_byok_skips_credits(redis: fakeredis.FakeAsyncRedis, clock: Clock) -> None:
    g = guard(redis, clock)
    await g.record(user_id="u1", provider="groq", model="a", usage=Usage(), byok=True)
    assert await redis.get(KEYS.user_credits("2026-03-01", "u1")) is None
    assert await redis.get(KEYS.model_usage("2026-03-01", "groq", "a")) == "1"


async def test_next_utc_day_resets(redis: fakeredis.FakeAsyncRedis, clock: Clock) -> None:
    g = guard(redis, clock)
    await spend(redis, "u1", 100)
    await use(redis, "groq", "a", 100)
    assert await tier(g) == "no_llm"
    clock.now = DAY2
    assert await tier(g) == "full"


async def test_today_reports_tier(redis: fakeredis.FakeAsyncRedis, clock: Clock) -> None:
    g = guard(redis, clock)
    await spend(redis, "u1", 100)
    usage = await g.today("u1", False)
    assert (usage.tier, usage.credits_used, usage.credits_limit) == ("no_llm", 100, 100)
