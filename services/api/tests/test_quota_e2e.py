"""End-to-end quota: real Gateway + RedisQuotaGuard + fakeredis + fake HTTP, injected clock."""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any

import fakeredis
import httpx
import pytest
import respx
from langgraph.checkpoint.memory import InMemorySaver
from pydantic import SecretStr

from budbyte_api.graphs.companion import quota_reply
from budbyte_api.graphs.supervisor import TurnDone, build_graph, run_turn
from budbyte_api.llm.chains import ChainConfig
from budbyte_api.llm.gateway import Gateway
from budbyte_api.llm.quota import RedisQuotaGuard
from budbyte_api.llm.types import LLMRequest, QuotaExhausted
from budbyte_api.queue import Lane
from budbyte_api.redis_keys import RedisKeys
from budbyte_api.settings import Settings

GROQ = "https://groq.test/v1/chat/completions"
DAY1 = datetime(2026, 3, 1, 10, 0, tzinfo=UTC).timestamp()
DAY2 = datetime(2026, 3, 2, 0, 0, 1, tzinfo=UTC).timestamp()
MIDNIGHT = datetime(2026, 3, 2, tzinfo=UTC)
KEYS = RedisKeys("e2e:")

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
            "groq": {"base_url": "https://groq.test/v1", "key": "groq_api_key", "family": "oss"},
            "gemini": {"base_url": "https://g.test/v1", "key": "gemini_api_key", "family": "gem"},
            "cloudflare": {
                "base_url": "https://cf.test/{cloudflare_account_id}/v1",
                "key": "cloudflare_api_token",
                "family": "cf",
                "own_keys": False,
            },
        },
        "chains": {
            "route": {"full": ["groq/a"], "small": ["groq/a"]},
            "extract": {"full": ["groq/a"]},
            "agent": {"full": ["groq/a"]},
            "judge": {"full": ["gemini/b"]},
        },
        "embeddings": EMBEDDINGS,
        "rerank": RERANK,
        "daily_limits": {"groq/a": 20, "gemini/b": 100},
    }
)


class Clock:
    def __init__(self) -> None:
        self.now = DAY1

    def __call__(self) -> float:
        return self.now


def settings(credits: int = 100) -> Settings:
    return Settings(
        environment="test",
        database_url=None,
        sentry_dsn=None,
        run_migrations_on_startup=False,
        user_daily_credits=credits,
        groq_api_key=SecretStr("gk-test"),
    )


def ok() -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "choices": [{"message": {"content": "hi"}}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1},
        },
    )


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
async def http() -> AsyncIterator[httpx.AsyncClient]:
    async with httpx.AsyncClient() as client:
        yield client


def make_gateway(
    http: httpx.AsyncClient,
    redis: fakeredis.FakeAsyncRedis,
    clock: Clock,
    *,
    credits: int = 100,
) -> Gateway:
    cfg = settings(credits)
    return Gateway(
        cfg,
        redis,
        KEYS,
        chains=CHAINS,
        http=http,
        clock=clock,
        quota=RedisQuotaGuard(redis, KEYS, CHAINS, cfg, available_providers={"groq"}, clock=clock),
    )


def request(user: str, lane: Lane = Lane.INTERACTIVE) -> LLMRequest:
    return LLMRequest(
        task="route", messages=[{"role": "user", "content": "hi"}], user_id=user, lane=lane
    )


@respx.mock
async def test_tier_ladder_then_recovers_after_utc_midnight(
    http: httpx.AsyncClient, fake_redis: fakeredis.FakeAsyncRedis, clock: Clock
) -> None:
    respx.post(GROQ).mock(return_value=ok())
    gw = make_gateway(http, fake_redis, clock)

    tiers: list[str] = []
    for _ in range(19):
        tiers.append((await gw.complete(request("u1"))).tier)
    assert tiers == ["full"] * 15 + ["small"] * 4  # headroom 0.25 -> small, 0.05 -> no_llm

    with pytest.raises(QuotaExhausted) as interactive:
        await gw.complete(request("u1"))
    assert (interactive.value.tier, interactive.value.retry_at) == ("no_llm", MIDNIGHT)
    with pytest.raises(QuotaExhausted) as ingest:
        await gw.complete(request("u1", Lane.INGEST))
    assert (ingest.value.tier, ingest.value.retry_at) == ("queued", MIDNIGHT)

    clock.now = DAY2
    assert (await gw.complete(request("u1"))).tier == "full"


@respx.mock
async def test_one_users_credits_do_not_block_another(
    http: httpx.AsyncClient, fake_redis: fakeredis.FakeAsyncRedis, clock: Clock
) -> None:
    respx.post(GROQ).mock(return_value=ok())
    gw = make_gateway(http, fake_redis, clock, credits=3)
    for _ in range(3):
        assert (await gw.complete(request("u1"))).tier == "full"
    with pytest.raises(QuotaExhausted) as exc:
        await gw.complete(request("u1"))
    assert exc.value.tier == "no_llm"
    assert (await gw.complete(request("u2"))).tier == "full"
    clock.now = DAY2
    assert (await gw.complete(request("u1"))).tier == "full"


@respx.mock
async def test_global_headroom_exhaustion_degrades_everyone(
    http: httpx.AsyncClient, fake_redis: fakeredis.FakeAsyncRedis, clock: Clock
) -> None:
    route = respx.post(GROQ).mock(return_value=ok())
    await fake_redis.set(KEYS.model_usage("2026-03-01", "groq", "a"), 20)  # whole day spent
    gw = make_gateway(http, fake_redis, clock)
    for user in ("u1", "u2", "u3"):
        with pytest.raises(QuotaExhausted) as exc:
            await gw.complete(request(user))
        assert exc.value.tier == "no_llm"
    assert route.call_count == 0
    clock.now = DAY2
    assert (await gw.complete(request("u2"))).tier == "full"


@respx.mock
async def test_run_turn_returns_no_llm_template_when_exhausted(
    http: httpx.AsyncClient, fake_redis: fakeredis.FakeAsyncRedis, clock: Clock
) -> None:
    route = respx.post(GROQ).mock(return_value=ok())
    await fake_redis.set(KEYS.user_credits("2026-03-01", "u1"), 100)
    gw = make_gateway(http, fake_redis, clock)
    graph = build_graph(
        gw,
        InMemorySaver(),
        canary="CANARY-x",
        clock=lambda: datetime(2026, 3, 1, 10, 0, tzinfo=UTC),
    )
    events: list[Any] = [
        e async for e in run_turn(graph, user_id="u1", channel="web", text="hello there")
    ]
    done = events[-1]
    assert isinstance(done, TurnDone)
    assert done.tier == "no_llm"
    assert done.text == quota_reply(MIDNIGHT)
    assert "until midnight UTC" in done.text
    assert route.call_count == 0  # no provider call for the template
