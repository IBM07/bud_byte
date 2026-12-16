"""Record-mode gateway: real providers, but isolated state.

Quota is unlimited, the cache is off, tracing is a no-op and Redis is an in-process fake under
an `evalrec:` prefix, so recording never touches real quota keys or the shared Redis.
Provider keys come from `Settings()` (env / .env).
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncIterator

import fakeredis

from budbyte_api.llm.gateway import Gateway
from budbyte_api.llm.tracing import NoopTracer
from budbyte_api.llm.types import (
    AllProvidersFailed,
    EmbedResult,
    LLMRequest,
    LLMResult,
    StreamEvent,
    UnlimitedQuota,
)
from budbyte_api.queue import Lane
from budbyte_api.redis_keys import RedisKeys
from budbyte_api.settings import Settings

EVAL_REDIS_PREFIX = "evalrec:"


class PacedGateway:
    """Spaces live calls out and waits out free-tier rate limits instead of recording failures."""

    def __init__(
        self, inner: Gateway, *, interval: float = 6.0, retry_wait: float = 30.0, retries: int = 4
    ) -> None:
        self._inner = inner
        self._interval = interval
        self._retry_wait = retry_wait
        self._retries = retries
        self._last = 0.0

    async def _pace(self) -> None:
        wait = self._last + self._interval - time.monotonic()
        if wait > 0:
            await asyncio.sleep(wait)
        self._last = time.monotonic()

    async def complete(self, req: LLMRequest) -> LLMResult:
        for attempt in range(self._retries + 1):
            await self._pace()
            try:
                return await self._inner.complete(req)
            except AllProvidersFailed:
                if attempt == self._retries:
                    raise
                await asyncio.sleep(self._retry_wait)
        raise AssertionError("unreachable")

    def stream(self, req: LLMRequest) -> AsyncIterator[StreamEvent]:
        async def gen() -> AsyncIterator[StreamEvent]:
            for attempt in range(self._retries + 1):
                await self._pace()
                try:
                    async for event in self._inner.stream(req):
                        yield event
                    return
                except AllProvidersFailed:
                    if attempt == self._retries:
                        raise
                    await asyncio.sleep(self._retry_wait)

        return gen()

    async def validate_key(self, provider: str, api_key: str) -> bool:
        return await self._inner.validate_key(provider, api_key)

    async def embed(self, texts: list[str], *, user_id: str | None, lane: Lane) -> EmbedResult:
        return await self._inner.embed(texts, user_id=user_id, lane=lane)

    async def rerank(self, query: str, texts: list[str], *, user_id: str | None) -> list[float]:
        return await self._inner.rerank(query, texts, user_id=user_id)

    async def aclose(self) -> None:
        await self._inner.aclose()


def build_live_gateway(settings: Settings | None = None) -> PacedGateway:
    """Callers must `await gateway.aclose()` when done."""
    return PacedGateway(_build(settings or Settings()))


def _build(settings: Settings) -> Gateway:
    return Gateway(
        settings,
        fakeredis.FakeAsyncRedis(decode_responses=True),
        RedisKeys(EVAL_REDIS_PREFIX),
        quota=UnlimitedQuota(),
        tracer=NoopTracer(),
    )
