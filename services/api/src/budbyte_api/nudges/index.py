"""The due index: a Redis sorted set of what fires when (ADR 0009).

Postgres is the truth. Callers write here only after their transaction commits, and
``reconcile`` rebuilds the set from Postgres, so a lost or stale entry heals itself.
Handlers must cope with a job for something that changed or already fired."""

from __future__ import annotations

import math
from collections.abc import Iterable
from datetime import datetime
from typing import Any, cast
from uuid import UUID

import structlog
from redis.asyncio import Redis
from redis.exceptions import RedisError, WatchError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from budbyte_api.commitments.types import NudgeEntry
from budbyte_api.models import Commitment, NudgeSettings
from budbyte_api.queue import Job, Lane, push_commands
from budbyte_api.redis_keys import RedisKeys

log = structlog.get_logger()

DISPATCH_LIMIT = 50
_RACE_RETRIES = 3

_reconcile_wanted = False


def score(at: datetime) -> int:
    """Whole seconds, rounded up so nothing fires before its time."""
    return math.ceil(at.timestamp())


def _nudge(user_id: UUID, commitment_id: UUID) -> str:
    return f"c:{user_id}:{commitment_id}"


def _checkin(user_id: UUID) -> str:
    return f"k:{user_id}"


def _job(member: str, due: float) -> Job | None:
    kind, _, rest = member.partition(":")
    user_id, _, commitment_id = rest.partition(":")
    if kind == "c" and commitment_id:
        return {
            "type": "nudge.fire",
            "user_id": user_id,
            "commitment_id": commitment_id,
            "due": int(due),
        }
    if kind == "k" and user_id:
        return {"type": "checkin.fire", "user_id": user_id, "due": int(due)}
    return None


def request_reconcile() -> None:
    """Ask this process's ticker to rebuild the index at its next tick."""
    global _reconcile_wanted
    _reconcile_wanted = True


def take_reconcile_request() -> bool:
    global _reconcile_wanted
    wanted, _reconcile_wanted = _reconcile_wanted, False
    return wanted


async def _write(redis: Redis, keys: RedisKeys, wanted: dict[str, datetime | None]) -> None:
    """Set or drop members. Never raises: the database change already happened, so a Redis
    failure only asks for a rebuild."""
    add = {m: score(at) for m, at in wanted.items() if at is not None}
    drop = [m for m, at in wanted.items() if at is None]
    try:
        async with redis.pipeline(transaction=True) as pipe:
            p = cast(Any, pipe)
            if add:
                p.zadd(keys.nudge_due(), add)
            if drop:
                p.zrem(keys.nudge_due(), *drop)
            await p.execute()
    except (RedisError, OSError) as exc:
        log.warning("nudge.index_write_failed", error=type(exc).__name__)
        request_reconcile()


async def sync(redis: Redis, keys: RedisKeys, user_id: UUID, entries: Iterable[NudgeEntry]) -> None:
    wanted = {_nudge(user_id, e.commitment_id): e.at for e in entries}
    if wanted:
        await _write(redis, keys, wanted)


async def set_checkin(redis: Redis, keys: RedisKeys, user_id: UUID, at: datetime | None) -> None:
    await _write(redis, keys, {_checkin(user_id): at})


async def dispatch_due(
    redis: Redis, keys: RedisKeys, *, now: float, limit: int = DISPATCH_LIMIT
) -> int:
    """Queue a job for everything due, and take it off the index, in one transaction: a crash
    can neither lose an item nor leave it half moved. Returns how many were queued.

    An idle call costs one Redis command."""
    r = cast(Any, redis)
    key = keys.nudge_due()
    if not await r.zrangebyscore(key, "-inf", now, start=0, num=1):
        return 0
    for _ in range(_RACE_RETRIES):
        async with redis.pipeline(transaction=True) as pipe:
            p = cast(Any, pipe)
            try:
                await p.watch(key)
                due: list[tuple[str, float]] = await p.zrangebyscore(
                    key, "-inf", now, start=0, num=limit, withscores=True
                )
                if not due:
                    return 0
                p.multi()
                queued = 0
                for member, at in due:
                    p.zrem(key, member)
                    job = _job(member, at)
                    if job is None:
                        log.error("nudge.index_bad_member_dropped")
                        continue
                    push_commands(pipe, keys, Lane.NUDGE, job)
                    queued += 1
                await p.execute()
            except WatchError:
                continue  # somebody changed the index; look again
        log.info("nudge.dispatched", jobs=queued)
        return queued
    return 0  # still contended: the next tick picks them up


async def reconcile(db: AsyncSession, redis: Redis, keys: RedisKeys) -> int:
    """Make the index match Postgres. Returns how many entries it should hold."""
    r = cast(Any, redis)
    key = keys.nudge_due()
    # Read the index first: an entry is written after its commit, so anything in it now that
    # Postgres does not know about a moment later is stale, never merely new.
    before: list[str] = await r.zrange(key, 0, -1)
    wanted: dict[str, int] = {}
    nudges = await db.execute(
        select(Commitment.user_id, Commitment.id, Commitment.next_nudge_at).where(
            Commitment.next_nudge_at.is_not(None)
        )
    )
    for user_id, commitment_id, at in nudges.all():
        assert at is not None
        wanted[_nudge(user_id, commitment_id)] = score(at)
    checkins = await db.execute(
        select(NudgeSettings.user_id, NudgeSettings.next_checkin_at).where(
            NudgeSettings.next_checkin_at.is_not(None)
        )
    )
    for user_id, at in checkins.all():
        assert at is not None
        wanted[_checkin(user_id)] = score(at)
    stale = [m for m in before if m not in wanted]
    if stale:
        await r.zrem(key, *stale)
    if wanted:
        await r.zadd(key, wanted)
    log.info("nudge.index_reconciled", entries=len(wanted), stale=len(stale))
    return len(wanted)
