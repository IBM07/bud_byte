"""Redis-backed job lanes with at-least-once delivery.

Lanes are Redis lists (``keys.queue(lane)``), drained in strict priority order:
interactive > nudge > ingest > eval. Every job JSON carries its lane as ``_lane``.

Delivery. A worker *claims* a job with LMOVE from the lane into its own processing list
(``keys.processing(worker_id)``). The job stays there until it is acked (LREM). If the worker
dies, the reaper (``reap``) sees its heartbeat (``keys.workers()`` ZSET) go stale and moves the
job back to the FRONT of its lane. Handlers must therefore be idempotent. Each reaper move
bumps the job's ``_redeliveries``; past ``MAX_REDELIVERIES`` the job is dropped as poisoned
(it keeps killing its worker), with a log line and a Sentry message but no payload.

Heartbeat. A worker is in the ``workers()`` ZSET ONLY while it owns jobs: it writes the
heartbeat when it claims, refreshes it every ``HEARTBEAT_SECONDS`` while a handler runs
(``keepalive``), and removes itself once its processing list is empty. An idle worker writes
nothing. Stale threshold: ``STALE_AFTER_SECONDS``.

Priority vs. blocking. (The ticket said BLMOVE; that wording is superseded by this design.)
BLMOVE takes ONE source key, so it cannot wait on four lanes at once. Instead the consumer
scans the lanes with non-blocking LMOVE in priority order, and when they are all empty it waits
with a single BLPOP on a wake list (``keys.queue_wake()``): every push adds one wake token, so a
job landing on ANY lane wakes an idle worker at once. A wake never carries the job itself; the
worker re-scans, so priority is always honoured.

Upstash command budget (idle worker, ``block_seconds`` = 25):

    BLPOP wake list, 1 per 25 s           ~104k / month  (the Phase 1 baseline)
    tick every TICK_SECONDS (300 s):
      ZRANGEBYSCORE (reaper) + 4 LMOVE    ~43k / month  (reap + lost-token rescan, one wakeup)
    heartbeat / ZADD / ZREM               0 while idle
    total                                 ~147k / month

Per job: ~4 extra commands (ZADD, LREM, LLEN, ZREM) plus ZADD every 30 s while it runs. The
4-command lane scan otherwise only runs after a wake token or while draining, never per poll.

Priority vs. blocking. BLMOVE takes ONE source key, so it cannot wait on four lanes at once.
Instead the consumer scans the lanes with non-blocking LMOVE in priority order, and when they
are all empty it waits with a single BLPOP on a wake list (``keys.queue_wake()``): every push
adds one wake token, so a job landing on ANY lane wakes an idle worker at once. A wake never
carries the job itself; the worker re-scans, so priority is always honoured.

Upstash command budget. An idle worker costs one BLPOP per ``block_seconds`` (the same as the
old BLPOP loop). The 4-command lane scan only runs after a wake token, after a claimed job,
and as a safety net every ``RESCAN_SECONDS`` (covers a lost token), never on every poll.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import time
from collections.abc import AsyncGenerator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from enum import Enum
from typing import Any, cast

import sentry_sdk
import structlog
from redis.asyncio import Redis
from redis.asyncio.client import Pipeline
from redis.exceptions import RedisError, WatchError

from budbyte_api.redis_keys import RedisKeys

log = structlog.get_logger()


class Lane(Enum):
    INTERACTIVE = "interactive"
    NUDGE = "nudge"
    INGEST = "ingest"
    EVAL = "eval"


PRIORITY: tuple[Lane, ...] = (Lane.INTERACTIVE, Lane.NUDGE, Lane.INGEST, Lane.EVAL)

Job = dict[str, Any]

LANE_FIELD = "_lane"
WAKE_TOKENS_MAX = 100  # bounds the wake list if nobody is consuming
TICK_SECONDS = 300.0  # reaper pass + lane rescan, in one wakeup
HEARTBEAT_SECONDS = 30.0  # refresh while a handler runs
STALE_AFTER_SECONDS = 90.0
MAX_REDELIVERIES = 3


def encode_job(job: Job, lane: Lane) -> str:
    return json.dumps({**job, LANE_FIELD: lane.value}, separators=(",", ":"))


def _decode(raw: str) -> tuple[Lane | None, Job]:
    """Parse a job. ``ValueError`` if it is not a JSON object. Lane is None when absent."""
    loaded = json.loads(raw)
    if not isinstance(loaded, dict):
        raise ValueError("job payload is not a JSON object")
    job = cast(Job, loaded)
    lane_name = job.pop(LANE_FIELD, None)
    try:
        return Lane(lane_name), job
    except ValueError:
        return None, job


def push_commands(
    pipe: Pipeline, keys: RedisKeys, lane: Lane, job: Job, *, front: bool = False
) -> None:
    """Queue (on ``pipe``) the writes that publish a job: the lane push plus a wake token."""
    raw = encode_job(job, lane)
    p = cast(Any, pipe)
    if front:
        p.lpush(keys.queue(lane.value), raw)
    else:
        p.rpush(keys.queue(lane.value), raw)
    p.lpush(keys.queue_wake(), "1")
    p.ltrim(keys.queue_wake(), 0, WAKE_TOKENS_MAX - 1)


async def enqueue(redis: Redis, keys: RedisKeys, lane: Lane, job: Job) -> None:
    async with redis.pipeline(transaction=True) as pipe:
        push_commands(pipe, keys, lane, job)
        await pipe.execute()


@dataclass(frozen=True, slots=True)
class Claimed:
    lane: Lane
    job: Job
    raw: str  # exact stored string: LREM needs it


class Consumer:
    """One worker's view of the queue: claim, ack, retry, release."""

    def __init__(
        self,
        redis: Redis,
        keys: RedisKeys,
        worker_id: str,
        *,
        now: Callable[[], float] = time.time,
        heartbeat_seconds: float = HEARTBEAT_SECONDS,
    ) -> None:
        self.redis = redis
        self.keys = keys
        self.worker_id = worker_id
        self._now = now
        self._heartbeat_seconds = heartbeat_seconds
        self._processing = keys.processing(worker_id)
        self._scan_due = False  # the startup tick scans anyway
        self._next_tick = 0.0

    async def _scan(self, *, heartbeat_first: bool) -> Claimed | None:
        """Claim the highest-priority job.

        ``heartbeat_first`` registers this worker BEFORE the claim, so a crash right after the
        LMOVE can never leave a job nobody is watching.
        """
        r = cast(Any, self.redis)
        if heartbeat_first:
            await self.heartbeat()
        for lane in PRIORITY:
            raw = await r.lmove(self.keys.queue(lane.value), self._processing, "LEFT", "RIGHT")
            if raw is None:
                continue
            if not heartbeat_first:
                await self.heartbeat()  # tick rescan only: a lost-token fallback path
            try:
                _, job = _decode(raw)
            except ValueError:
                await r.lrem(self._processing, 1, raw)
                await self._settle()
                raise
            return Claimed(lane, job, raw)
        if heartbeat_first:
            await self._settle()
        return None

    async def next(self, block_seconds: float) -> Claimed | None:
        """Claim the next job (highest lane first), waiting up to ``block_seconds`` if idle.

        Raises ``ValueError`` for a payload that is not a JSON object (already dropped).
        """
        now = self._now()
        if now >= self._next_tick:
            # The periodic tick: reap dead workers and rescan the lanes in the same wakeup.
            await reap(self.redis, self.keys, now=self._now)
            self._next_tick = now + TICK_SECONDS
            got = await self._scan(heartbeat_first=self._scan_due)
            if got is not None:
                self._scan_due = True  # drain until the lanes are empty
                return got
            self._scan_due = False
        elif self._scan_due:
            got = await self._scan(heartbeat_first=True)
            if got is not None:
                return got
            self._scan_due = False
        woke = await cast(Any, self.redis).blpop([self.keys.queue_wake()], timeout=block_seconds)
        if woke is None:
            return None
        self._scan_due = True
        got = await self._scan(heartbeat_first=True)
        if got is None:
            self._scan_due = False  # token was for a job another worker already took
        return got

    async def _settle(self) -> None:
        """Leave the heartbeat set once nothing is in flight: an idle worker writes nothing."""
        r = cast(Any, self.redis)
        if await r.llen(self._processing) == 0:
            await r.zrem(self.keys.workers(), self.worker_id)

    async def ack(self, claimed: Claimed) -> None:
        await cast(Any, self.redis).lrem(self._processing, 1, claimed.raw)
        await self._settle()

    async def retry(self, claimed: Claimed, job: Job) -> None:
        """Atomically replace a failed job with its retry at the back of its lane."""
        async with self.redis.pipeline(transaction=True) as pipe:
            cast(Any, pipe).lrem(self._processing, 1, claimed.raw)
            push_commands(pipe, self.keys, claimed.lane, job)
            await pipe.execute()
        await self._settle()

    async def release(self, claimed: Claimed) -> None:
        """Atomically hand a claimed job back to the FRONT of its lane."""
        async with self.redis.pipeline(transaction=True) as pipe:
            cast(Any, pipe).lrem(self._processing, 1, claimed.raw)
            push_commands(pipe, self.keys, claimed.lane, claimed.job, front=True)
            await pipe.execute()
        await self._settle()

    async def release_all(self) -> int:
        """On graceful stop: hand back everything still in this worker processing list.

        Not counted as a redelivery: the job did not crash its worker.
        """
        return await _requeue_processing(self.redis, self.keys, self.worker_id, count=False)

    async def heartbeat(self) -> None:
        await cast(Any, self.redis).zadd(self.keys.workers(), {self.worker_id: self._now()})

    async def deregister(self) -> None:
        await cast(Any, self.redis).zrem(self.keys.workers(), self.worker_id)

    @asynccontextmanager
    async def keepalive(self) -> AsyncGenerator[None]:
        """Refresh the heartbeat while a handler runs, so a long job never looks crashed."""

        async def beat() -> None:
            while True:
                await asyncio.sleep(self._heartbeat_seconds)
                try:
                    await self.heartbeat()
                except (RedisError, OSError) as exc:
                    log.warning("worker.heartbeat_failed", error=type(exc).__name__)

        task = asyncio.ensure_future(beat())
        try:
            yield
        finally:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task


async def _requeue_processing(
    redis: Redis, keys: RedisKeys, worker_id: str, *, count: bool = True
) -> int:
    """Move every item of a worker processing list to the front of its lane. Race-safe.

    ``count`` marks each move as a redelivery (a crash); a job past ``MAX_REDELIVERIES`` is
    dropped as poisoned instead. Returns the number of jobs re-queued.
    """
    proc = keys.processing(worker_id)
    moved = 0
    async with redis.pipeline(transaction=True) as pipe:
        p = cast(Any, pipe)
        try:
            await p.watch(proc)
            items: list[str] = await p.lrange(proc, 0, -1)
            p.multi()
            # Claims were appended on the right, oldest first. Pushing newest-first to the
            # front leaves the oldest claim at the very head of its lane.
            for raw in reversed(items):
                try:
                    lane, job = _decode(raw)
                except ValueError:
                    log.error("queue.reaper_bad_payload_dropped")
                    p.lrem(proc, 1, raw)
                    continue
                p.lrem(proc, 1, raw)
                lane = lane or Lane.INTERACTIVE
                if count:
                    job["_redeliveries"] = int(job.get("_redeliveries", 0)) + 1
                    if job["_redeliveries"] > MAX_REDELIVERIES:
                        log.error(
                            "worker.job_poisoned",
                            type=job.get("type"),
                            lane=lane.value,
                            update_id=job.get("update_id"),
                            redeliveries=job["_redeliveries"],
                        )
                        sentry_sdk.capture_message("worker.job_poisoned", level="error")
                        continue
                push_commands(pipe, keys, lane, job, front=True)
                moved += 1
            await p.execute()
        except WatchError:
            return 0  # the owner or another reaper touched it; the next pass retries
    return moved


async def reap(
    redis: Redis,
    keys: RedisKeys,
    *,
    now: Callable[[], float] = time.time,
    stale_after: float = STALE_AFTER_SECONDS,
) -> int:
    """Re-queue jobs of workers whose heartbeat is older than ``stale_after``. Returns the count."""
    r = cast(Any, redis)
    stale: list[str] = await r.zrangebyscore(keys.workers(), "-inf", now() - stale_after)
    total = 0
    for worker_id in stale:
        total += await _requeue_processing(redis, keys, worker_id)
        if await r.llen(keys.processing(worker_id)) == 0:
            await r.zrem(keys.workers(), worker_id)
    if total:
        log.warning("queue.reaped", jobs=total, workers=len(stale))
    return total
