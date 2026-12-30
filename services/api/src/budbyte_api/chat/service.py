"""ChatService: the per-user turn lock around ``graphs.run_turn``, shared by web and Telegram."""

from __future__ import annotations

import asyncio
import contextlib
import secrets
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import structlog
from redis.asyncio import Redis
from redis.exceptions import RedisError, WatchError

from budbyte_api.graphs import (
    Graph,
    Turn,
    TurnDone,
    TurnEvent,
    append_turn,
    delete_thread,
    hide_history,
    history,
    run_turn,
)
from budbyte_api.memory.service import MemoryService
from budbyte_api.memory.types import Trust
from budbyte_api.queue import Lane, enqueue
from budbyte_api.redis_keys import RedisKeys

log = structlog.get_logger()

LOCK_TTL_MS = 60_000
WAIT_FIRST_SECONDS = 0.05
WAIT_MAX_SECONDS = 0.5
# Telegram replies only after the post-turn work, so a slow database must not hold the reply.
# Total bound; the ingest enqueue and the episode touch get half each.
POST_TURN_TIMEOUT_S = 3.0
# Forgetting waits this long for a reply that is being written, then asks to try again.
HIDE_WAIT_S = 8.0

# Longer than any waiting job or turn can still be around.
DELETED_TTL_S = 7 * 24 * 3600
WHOLE_HISTORY = 1_000_000

Sleep = Callable[[float], Awaitable[None]]


class TurnBusy(Exception):  # noqa: N818 - public name used by routes and the worker
    """The user's previous turn is still running after the lock wait ran out."""


class AccountDeleted(Exception):  # noqa: N818 - a state, like ``TurnBusy``
    """The account was deleted while this turn waited for its place."""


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
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
        memory: MemoryService | None = None,
    ) -> None:
        self.memory = memory  # also reached by the worker via ``chat``
        self._graph = graph
        self._redis = redis
        self._keys = keys
        self._lock_timeout = lock_timeout
        self._ttl_ms = lock_ttl_ms
        self._sleep = sleep
        self._heartbeat_sleep = heartbeat_sleep
        self._clock = clock
        self._now = now

    async def turn(
        self,
        user_id: str,
        channel: str,
        text: str,
        *,
        timezone: str = "UTC",
        trust: Trust = "trusted",
        message_id: str | None = None,
    ) -> AsyncIterator[TurnEvent]:
        """Run one turn under the user's lock. Raises ``TurnBusy`` before yielding anything.

        ``trust`` is "untrusted" for text the user did not write (a forwarded Telegram message).
        ``message_id``: the same one for every try of a message that may arrive twice."""
        key = self._keys.turn_lock(user_id)
        token = await self._acquire(key)
        try:
            await self._refuse_deleted(user_id)
        except BaseException:
            await self._release(key, token)
            raise
        heartbeat = asyncio.create_task(self._heartbeat(key, token))
        try:
            resume = message_id is not None
            # The user turn's id: chat history and memory share it.
            message_id = message_id or uuid4().hex
            async for event in run_turn(
                self._graph,
                user_id=user_id,
                channel=channel,
                text=text,
                message_id=message_id,
                timezone=timezone,
                trust=trust,
                resume=resume,
            ):
                yield event
                if isinstance(event, TurnDone):
                    # After the yield so the user is not kept waiting, and under the lock so
                    # episodes are touched in turn order. Both consumers (web SSE, Telegram)
                    # iterate to the end, so this always runs after a finished turn.
                    await self._after_turn(
                        user_id, channel, text, message_id, trust, timezone, event
                    )
        finally:
            heartbeat.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await heartbeat
            await self._release(key, token)

    async def _after_turn(
        self,
        user_id: str,
        channel: str,
        text: str,
        message_id: str,
        trust: Trust,
        timezone: str,
        done: TurnDone,
    ) -> None:
        """Queue extraction, then track the episode. Never fails the turn.

        Extraction goes first and each step has its own try and half of the bound, so a slow
        or failing episode touch can never drop it."""
        if self.memory is None:
            return
        at = datetime.fromisoformat(done.user_at) if done.user_at else datetime.now(UTC)
        step_bound = POST_TURN_TIMEOUT_S / 2
        try:
            async with asyncio.timeout(step_bound):
                await self._enqueue_ingest(
                    user_id, channel, text, message_id, trust, timezone, done, at
                )
        except Exception as exc:
            log.warning("memory.post_turn_failed", step="ingest", error=type(exc).__name__)
        try:
            async with asyncio.timeout(step_bound):
                await self._touch_episode(user_id, channel, message_id, at)
        except Exception as exc:
            log.warning("memory.post_turn_failed", step="touch", error=type(exc).__name__)

    async def _enqueue_ingest(
        self,
        user_id: str,
        channel: str,
        text: str,
        message_id: str,
        trust: Trust,
        timezone: str,
        done: TurnDone,
        at: datetime,
    ) -> None:
        await enqueue(
            self._redis,
            self._keys,
            Lane.INGEST,
            {
                "type": "memory.ingest",
                "user_id": user_id,
                "message_id": message_id,
                "text": text,
                "channel": channel,
                "trust": trust,
                "timezone": timezone,
                "at": at.isoformat(),
                "reply_id": done.message_id,  # the reply a found to-do is added to
                "todos": not done.todos_handled,
                # Saved already, or a "forget ..." request that extraction would re-save.
                "skip_extract": done.memory_saved
                or done.memory_mode == "forget"
                or (done.todos_handled and not done.other_facts),
            },
        )

    async def _touch_episode(
        self, user_id: str, channel: str, message_id: str, at: datetime
    ) -> None:
        if self.memory is None:
            return
        closed = await self.memory.episodes.touch(
            UUID(user_id), at=at, channel=channel, message_id=message_id
        )
        if closed is not None:
            await enqueue(
                self._redis,
                self._keys,
                Lane.INGEST,
                {"type": "episode.summarize", "user_id": user_id, "episode_id": str(closed)},
            )

    async def append_buddy_turn(
        self, user_id: str, *, turn_id: str, text: str, channel: str, at: datetime
    ) -> None:
        """Add something the buddy said on its own (a nudge) to the thread, once per
        ``turn_id``. Raises ``TurnBusy`` when a turn is running for too long."""
        key = self._keys.turn_lock(user_id)
        token = await self._acquire(key)
        try:
            await self._refuse_deleted(user_id)
            await append_turn(
                self._graph,
                user_id,
                Turn(id=turn_id, role="buddy", text=text, at=at.isoformat(), channel=channel),
            )
        finally:
            await self._release(key, token)

    async def hide_history(self, user_id: str) -> None:
        """No AI reads what was said until now. Raises ``TurnBusy`` while a turn is running."""
        key = self._keys.turn_lock(user_id)
        token = await self._acquire(key, wait=HIDE_WAIT_S)
        try:
            await hide_history(self._graph, user_id, self._now())
        finally:
            await self._release(key, token)

    async def _refuse_deleted(self, user_id: str) -> None:
        if await self._redis.exists(self._keys.account_deleted(user_id)):
            raise AccountDeleted

    async def erase(self, user_id: str, delete_rows: Callable[[], Awaitable[None]]) -> list[str]:
        """Delete the conversation, then the user's rows, with no turn in between or after.
        Returns the ids its messages had. Raises ``TurnBusy`` while a turn is running."""
        key = self._keys.turn_lock(user_id)
        token = await self._acquire(key, wait=HIDE_WAIT_S)
        heartbeat = asyncio.create_task(self._heartbeat(key, token))
        try:
            ids = [t["id"] for t in await self.whole_history(user_id)]
            await delete_thread(self._graph, user_id)
            await delete_rows()
            try:
                await self._redis.set(self._keys.account_deleted(user_id), "1", ex=DELETED_TTL_S)
            except (RedisError, OSError) as exc:  # the account is gone all the same
                log.warning("account.marker_failed", error=type(exc).__name__)
            return ids
        finally:
            heartbeat.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await heartbeat
            await self._release(key, token)

    async def whole_history(self, user_id: str) -> list[Turn]:
        return await history(self._graph, user_id, WHOLE_HISTORY)

    async def history(
        self, user_id: str, limit: int = 50, *, readable_only: bool = False
    ) -> list[Turn]:
        return await history(self._graph, user_id, limit, readable_only=readable_only)

    async def _acquire(self, key: str, *, wait: float | None = None) -> str:
        token = secrets.token_hex(16)
        deadline = self._clock() + (self._lock_timeout if wait is None else wait)
        delay = WAIT_FIRST_SECONDS
        while True:
            if await self._redis.set(key, token, nx=True, px=self._ttl_ms):
                return token
            if await self._redis.get(key) == token:
                return token  # taken, but the answer was lost and the client asked again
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
