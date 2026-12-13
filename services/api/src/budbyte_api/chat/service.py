"""ChatService: the per-user turn lock around ``graphs.run_turn``, shared by web and Telegram."""

from __future__ import annotations

import asyncio
import contextlib
import secrets
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any

import structlog
from redis.asyncio import Redis
from redis.exceptions import WatchError

from budbyte_api.graphs import Graph, Turn, TurnEvent, history, run_turn
from budbyte_api.memory.service import MemoryService
from budbyte_api.redis_keys import RedisKeys

log = structlog.get_logger()

LOCK_TTL_MS = 60_000
WAIT_FIRST_SECONDS = 0.05
WAIT_MAX_SECONDS = 0.5

Sleep = Callable[[float], Awaitable[None]]


class TurnBusy(Exception):  # noqa: N818 - public name used by routes and the worker
    """The user's previous turn is still running after the lock wait ran out."""


class ChatService:
    """Serializes turns per user (D5): the checkpointer is not safe for concurrent writes
    to one thread.

    The lock is ``SET NX PX`` with a random token. Release and refresh are compare-and-act
    under WATCH, so a turn that outlived its lock can never free or extend another turn's.
    A heartbeat extends the TTL while a long reply streams. ``sleep`` and ``clock`` are
    injected so tests never really wait (``heartbeat_sleep`` paces the TTL refresh).
    """

    def __init__(
        self,
        graph: Graph,
        redis: Redis,
        keys: RedisKeys,
        *,
        lock_timeout: float = 30.0,
        lock_ttl_ms: int = LOCK_TTL_MS,
        sleep: Sleep = asyncio.sleep,
        heartbeat_sleep: Sleep = asyncio.sleep,
        clock: Callable[[], float] = time.monotonic,
        memory: MemoryService | None = None,
    ) -> None:
        self.memory = memory  # used by turn() from ticket 04; the worker reaches it via ``chat``
        self._graph = graph
        self._redis = redis
        self._keys = keys
        self._lock_timeout = lock_timeout
        self._ttl_ms = lock_ttl_ms
        self._sleep = sleep
        self._heartbeat_sleep = heartbeat_sleep
        self._clock = clock

    async def turn(
        self, user_id: str, channel: str, text: str, *, timezone: str = "UTC"
    ) -> AsyncIterator[TurnEvent]:
        """Run one turn under the user's lock. Raises ``TurnBusy`` before yielding anything."""
        key = self._keys.turn_lock(user_id)
        token = await self._acquire(key)
        heartbeat = asyncio.create_task(self._heartbeat(key, token))
        try:
            async for event in run_turn(
                self._graph, user_id=user_id, channel=channel, text=text, timezone=timezone
            ):
                yield event
        finally:
            heartbeat.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await heartbeat
            await self._release(key, token)

    async def history(self, user_id: str, limit: int = 50) -> list[Turn]:
        return await history(self._graph, user_id, limit)

    async def _acquire(self, key: str) -> str:
        token = secrets.token_hex(16)
        deadline = self._clock() + self._lock_timeout
        delay = WAIT_FIRST_SECONDS
        while True:
            if await self._redis.set(key, token, nx=True, px=self._ttl_ms):
                return token
            if self._clock() >= deadline:
                raise TurnBusy
            await self._sleep(delay)
            delay = min(delay * 2, WAIT_MAX_SECONDS)

    async def _heartbeat(self, key: str, token: str) -> None:
        interval = self._ttl_ms / 3000
        while True:
            await self._heartbeat_sleep(interval)  # real time by default
            try:
                if not await self._if_owner(key, token, extend=True):
                    return  # lost the lock; nothing left to refresh
            except Exception as exc:
                log.warning("chat.lock_refresh_failed", error=type(exc).__name__)

    async def _release(self, key: str, token: str) -> None:
        try:
            await asyncio.shield(self._if_owner(key, token, extend=False))
        except Exception as exc:
            # The TTL frees the lock; a failed release must not mask the turn's outcome.
            log.warning("chat.lock_release_failed", error=type(exc).__name__)

    async def _if_owner(self, key: str, token: str, *, extend: bool) -> bool:
        """Delete (or extend) the lock only if it still holds ``token``."""
        redis: Any = self._redis
        async with redis.pipeline(transaction=True) as pipe:
            try:
                await pipe.watch(key)
                if await pipe.get(key) != token:
                    return False
                pipe.multi()
                if extend:
                    pipe.pexpire(key, self._ttl_ms)
                else:
                    pipe.delete(key)
                await pipe.execute()
            except WatchError:
                return False
        return True
