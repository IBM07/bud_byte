from __future__ import annotations

import fakeredis
import pytest
from pydantic import BaseModel

from budbyte_api.llm.cache import RedisResponseCache, cache_digest
from budbyte_api.llm.types import LLMRequest, LLMResult, Usage
from budbyte_api.redis_keys import RedisKeys


class Out(BaseModel):
    answer: str


def req(**kw: object) -> LLMRequest:
    base: dict[str, object] = {
        "task": "route",
        "messages": [{"role": "user", "content": "Hello   there\n"}],
        "prompt_version": "v1",
        "temperature": 0.0,
    }
    base.update(kw)
    return LLMRequest(**base)  # type: ignore[arg-type]


def result(parsed: BaseModel | None = None, tier: str = "full") -> LLMResult:
    return LLMResult(
        text='{"answer": "hi"}',
        parsed=parsed,
        provider="groq",
        model="m",
        tier=tier,  # type: ignore[arg-type]
        usage=Usage(3, 2),
        latency_ms=42,
    )


@pytest.fixture
def cache() -> RedisResponseCache:
    return RedisResponseCache(fakeredis.FakeAsyncRedis(decode_responses=True), RedisKeys("t:"))


async def test_miss_then_hit(cache: RedisResponseCache) -> None:
    assert await cache.get(req()) is None
    await cache.put(req(), result())
    hit = await cache.get(req())
    assert hit is not None
    assert hit.cached is True
    assert hit.text == '{"answer": "hi"}'
    assert hit.usage == Usage(3, 2)
    assert (hit.provider, hit.model, hit.tier) == ("groq", "m", "full")


async def test_whitespace_normalised_but_case_is_not(cache: RedisResponseCache) -> None:
    await cache.put(req(), result())
    same = req(messages=[{"role": "user", "content": "  Hello there "}])
    assert await cache.get(same) is not None
    other = req(messages=[{"role": "user", "content": "hello there"}])
    assert await cache.get(other) is None


async def test_needs_prompt_version(cache: RedisResponseCache) -> None:
    await cache.put(req(prompt_version=None), result())
    assert await cache.get(req(prompt_version=None)) is None
    await cache.put(req(), result())
    assert await cache.get(req(prompt_version="v2")) is None  # version is part of the key


async def test_temperature_rule(cache: RedisResponseCache) -> None:
    await cache.put(req(temperature=0.31), result())
    assert await cache.get(req(temperature=0.31)) is None
    await cache.put(req(temperature=0.3), result())
    assert await cache.get(req(temperature=0.3)) is not None


async def test_task_is_part_of_key(cache: RedisResponseCache) -> None:
    await cache.put(req(), result())
    assert await cache.get(req(task="extract")) is None


async def test_parsed_is_rehydrated(cache: RedisResponseCache) -> None:
    r = req(response_model=Out)
    await cache.put(r, result(parsed=Out(answer="hi")))
    hit = await cache.get(r)
    assert hit is not None
    assert hit.parsed == Out(answer="hi")


async def test_degraded_tier_is_not_cached(cache: RedisResponseCache) -> None:
    await cache.put(req(), result(tier="small"))
    assert await cache.get(req()) is None


async def test_corrupt_entry_is_a_miss() -> None:
    redis = fakeredis.FakeAsyncRedis(decode_responses=True)
    keys = RedisKeys("t:")
    await redis.set(keys.llm_cache(cache_digest(req())), "not json")
    assert await RedisResponseCache(redis, keys).get(req()) is None


async def test_ttl_is_set() -> None:
    redis = fakeredis.FakeAsyncRedis(decode_responses=True)
    keys = RedisKeys("t:")
    await RedisResponseCache(redis, keys).put(req(), result())
    ttl = await redis.ttl(keys.llm_cache(cache_digest(req())))
    assert 0 < ttl <= 86400


async def test_a_fresh_request_skips_the_cache_but_fills_it(cache: RedisResponseCache) -> None:
    await cache.put(req(fresh=True), result())
    assert await cache.get(req(fresh=True)) is None
    assert await cache.get(req()) is not None
