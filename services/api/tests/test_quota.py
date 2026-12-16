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

EMBEDDINGS = {
    "model": "cloudflare/@cf/baai/bge-small-en-v1.5",
    "dims": 384,
    "max_batch": 50,
    "daily_limit": 5000,
    "per_user_daily_limit": 500,
}

RERANK = {
    "model": "cloudflare/@cf/baai/bge-reranker-base",
    "max_contexts": 10,
    "daily_limit": 5000,
    "per_user_daily_limit": 500,
}

CHAINS = ChainConfig.model_validate(
    {
        "providers": {
            "groq": {"base_url": "https://g.test/v1", "key": "groq_api_key", "family": "oss"},
            "gemini": {"base_url": "https://m.test/v1", "key": "gemini_api_key", "family": "gem"},
            "cloudflare": {
                "base_url": "https://cf.test/{cloudflare_account_id}/v1",
                "key": "cloudflare_api_token",
                "family": "cf",
                "own_keys": False,
            },
        },
        "chains": {
            "route": {"full": ["groq/a"]},
            "extract": {"full": ["groq/a"]},
            "agent": {"full": ["groq/a", "gemini/b"]},
            "judge": {"full": ["gemini/b"]},
        },
        "embeddings": EMBEDDINGS,
        "rerank": RERANK,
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


async def load(redis: fakeredis.FakeAsyncRedis, n: int) -> None:
    """Put every step of the agent chain at ``n`` of its 100 daily requests."""
    await use(redis, "groq", "a", n)
    await use(redis, "gemini", "b", n)


async def tier(g: RedisQuotaGuard, lane: Lane = Lane.INTERACTIVE) -> str:
    return (await g.decide(user_id="u1", lane=lane, task="agent")).tier


async def test_fresh_user_gets_full(redis: fakeredis.FakeAsyncRedis, clock: Clock) -> None:
    assert await tier(guard(redis, clock)) == "full"


async def test_credits_scale_with_headroom(redis: fakeredis.FakeAsyncRedis, clock: Clock) -> None:
    g = guard(redis, clock)
    assert (await g.today("u1", False)).credits_limit == 100  # headroom 1.0
    await load(redis, 75)  # headroom 0.25 -> scale 0.5
    assert (await g.today("u1", False)).credits_limit == 50
    await load(redis, 90)  # headroom 0.1 -> scale clamped at 0.2
    assert (await g.today("u1", False)).credits_limit == 20


async def test_ladder_full_small_no_llm(redis: fakeredis.FakeAsyncRedis, clock: Clock) -> None:
    g = guard(redis, clock)
    await load(redis, 70)  # headroom 0.30 > 0.25 -> full
    assert await tier(g) == "full"
    await load(redis, 75)  # exactly 0.25 -> small
    assert await tier(g) == "small"
    await load(redis, 94)  # 0.06 -> small (credits limit 20, used 0)
    assert await tier(g) == "small"
    await load(redis, 95)  # 0.05 -> no_llm
    decision = await g.decide(user_id="u1", lane=Lane.INTERACTIVE, task="agent")
    assert decision.tier == "no_llm"
    assert decision.retry_at == datetime(2026, 3, 2, tzinfo=UTC)


async def test_one_used_up_step_does_not_block_the_rest_of_the_chain(
    redis: fakeredis.FakeAsyncRedis, clock: Clock
) -> None:
    await use(redis, "groq", "a", 100)
    assert await tier(guard(redis, clock)) == "full"  # gemini is untouched
    await use(redis, "gemini", "b", 80)
    assert await tier(guard(redis, clock)) == "small"  # best step has 0.2 left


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
    decision = await g.decide(user_id="u1", lane=Lane.NUDGE, task="agent")
    assert decision.retry_at == datetime(2026, 3, 2, tzinfo=UTC)


async def test_full_decision_has_no_retry_at(redis: fakeredis.FakeAsyncRedis, clock: Clock) -> None:
    d = await guard(redis, clock).decide(user_id="u1", lane=Lane.INTERACTIVE, task="agent")
    assert d.retry_at is None


async def test_eval_lane_needs_more_headroom(redis: fakeredis.FakeAsyncRedis, clock: Clock) -> None:
    g = guard(redis, clock)
    await load(redis, 65)  # headroom 0.35: full for interactive, small for eval
    assert await tier(g, Lane.INTERACTIVE) == "full"
    assert await tier(g, Lane.EVAL) == "small"
    await load(redis, 55)  # 0.45 > 0.4
    assert await tier(g, Lane.EVAL) == "full"


async def test_own_key_users_are_shown_the_full_tier(
    redis: fakeredis.FakeAsyncRedis, clock: Clock
) -> None:
    g = guard(redis, clock)
    await spend(redis, "u1", 10_000)
    await load(redis, 100)
    usage = await g.today("u1", True)
    assert (usage.tier, usage.byok) == ("full", True)


async def test_no_user_is_not_credit_capped(redis: fakeredis.FakeAsyncRedis, clock: Clock) -> None:
    d = await guard(redis, clock).decide(user_id=None, lane=Lane.NUDGE, task="agent")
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


async def test_own_key_calls_do_not_use_the_shared_allowance(
    redis: fakeredis.FakeAsyncRedis, clock: Clock
) -> None:
    g = guard(redis, clock)
    await g.record(user_id="u1", provider="groq", model="a", usage=Usage(), byok=True)
    assert await redis.get(KEYS.user_credits("2026-03-01", "u1")) is None
    assert await redis.get(KEYS.model_usage("2026-03-01", "groq", "a")) is None


async def test_next_utc_day_resets(redis: fakeredis.FakeAsyncRedis, clock: Clock) -> None:
    g = guard(redis, clock)
    await spend(redis, "u1", 100)
    await load(redis, 100)
    assert await tier(g) == "no_llm"
    clock.now = DAY2
    assert await tier(g) == "full"


async def test_today_reports_tier(redis: fakeredis.FakeAsyncRedis, clock: Clock) -> None:
    g = guard(redis, clock)
    await spend(redis, "u1", 100)
    usage = await g.today("u1", False)
    assert (usage.tier, usage.credits_used, usage.credits_limit) == ("no_llm", 100, 100)
