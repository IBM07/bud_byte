"""The worker's clock: every minute, queue what is due. Touches Postgres only to rebuild the
index (at start, once a day, or after a failed index write)."""

from __future__ import annotations

import asyncio
import contextlib
import time
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager

import structlog
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from budbyte_api.nudges import index
from budbyte_api.redis_keys import RedisKeys

log = structlog.get_logger()

INTERVAL_SECONDS = 60.0
RECONCILE_SECONDS = 24 * 3600.0
RECONCILE_RETRY_SECONDS = 300.0

SessionScope = Callable[[], AbstractAsyncContextManager[AsyncSession]]


async def run_ticker(
    redis: Redis,
    keys: RedisKeys,
    scope: SessionScope | None,
    stop: asyncio.Event,
    *,
    interval: float = INTERVAL_SECONDS,
    clock: Callable[[], float] = time.time,
) -> None:
    """Run until ``stop``. Survives every error: a missed tick is caught up by the next one."""
    reconcile_at = 0.0
    while not stop.is_set():
        if scope is not None and (index.take_reconcile_request() or clock() >= reconcile_at):
            try:
                async with scope() as db:
                    await index.reconcile(db, redis, keys)
                reconcile_at = clock() + RECONCILE_SECONDS
            except Exception as exc:
                log.warning("nudge.reconcile_failed", error=type(exc).__name__)
                reconcile_at = clock() + RECONCILE_RETRY_SECONDS
        try:
            await index.dispatch_due(redis, keys, now=clock())
        except Exception as exc:
            log.warning("nudge.tick_failed", error=type(exc).__name__)
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), interval)
