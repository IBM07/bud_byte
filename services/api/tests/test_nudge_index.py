"""Due index and ticker on fake Redis."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from typing import Any, cast
from uuid import uuid4

import fakeredis
import pytest
from redis.exceptions import ConnectionError as RedisDown

from budbyte_api.commitments.types import NudgeEntry
from budbyte_api.nudges import index
from budbyte_api.nudges.ticker import run_ticker
from budbyte_api.queue import Consumer
from budbyte_api.redis_keys import RedisKeys

DUE = datetime(2026, 12, 28, 14, 0, tzinfo=UTC)
T = DUE.timestamp()


async def _jobs(redis: fakeredis.FakeAsyncRedis, keys: RedisKeys) -> list[dict[str, Any]]:
    return [json.loads(raw) for raw in await redis.lrange(keys.queue("nudge"), 0, -1)]


@pytest.fixture(autouse=True)
def _no_leftover_request() -> None:  # pyright: ignore[reportUnusedFunction]
    index.take_reconcile_request()


async def test_nothing_fires_early_and_due_items_fire_once(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys
) -> None:
    user, cid = uuid4(), uuid4()
    at = DUE + timedelta(microseconds=1)
    await index.sync(fake_redis, keys, user, [NudgeEntry(cid, at)])
    await index.set_checkin(fake_redis, keys, user, DUE)
    assert await index.dispatch_due(fake_redis, keys, now=T - 1) == 0
    assert await index.dispatch_due(fake_redis, keys, now=T) == 1  # the check-in only
    assert await index.dispatch_due(fake_redis, keys, now=T + 1) == 1
    assert await index.dispatch_due(fake_redis, keys, now=T + 60) == 0
    jobs = await _jobs(fake_redis, keys)
    assert [(j["type"], j["user_id"], j["due"]) for j in jobs] == [
        ("checkin.fire", str(user), int(T)),
        ("nudge.fire", str(user), int(T) + 1),
    ]
    assert jobs[1]["commitment_id"] == str(cid)


async def test_two_dispatchers_never_queue_the_same_item_twice(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys
) -> None:
    user = uuid4()
    await index.sync(fake_redis, keys, user, [NudgeEntry(uuid4(), DUE) for _ in range(20)])
    counts = await asyncio.gather(*(index.dispatch_due(fake_redis, keys, now=T) for _ in range(4)))
    assert sum(counts) == 20
    ids = [j["commitment_id"] for j in await _jobs(fake_redis, keys)]
    assert len(ids) == len(set(ids)) == 20


async def test_rescheduling_moves_the_entry_and_none_removes_it(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys
) -> None:
    user, cid = uuid4(), uuid4()
    await index.sync(fake_redis, keys, user, [NudgeEntry(cid, DUE)])
    await index.sync(fake_redis, keys, user, [NudgeEntry(cid, DUE + timedelta(hours=1))])
    assert await index.dispatch_due(fake_redis, keys, now=T) == 0
    await index.sync(fake_redis, keys, user, [NudgeEntry(cid, None)])
    assert await fake_redis.zcard(keys.nudge_due()) == 0


async def test_a_bad_member_is_dropped_not_looped(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys
) -> None:
    await fake_redis.zadd(keys.nudge_due(), {"junk": 1})
    assert await index.dispatch_due(fake_redis, keys, now=T) == 0
    assert await fake_redis.zcard(keys.nudge_due()) == 0


async def test_a_worker_can_claim_what_was_dispatched(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys
) -> None:
    await index.set_checkin(fake_redis, keys, uuid4(), DUE)
    await index.dispatch_due(fake_redis, keys, now=T)
    claimed = await Consumer(fake_redis, keys, "w1").next(0.1)
    assert claimed is not None
    assert (claimed.lane.value, claimed.job["type"]) == ("nudge", "checkin.fire")


async def test_a_failed_write_asks_for_a_rebuild(keys: RedisKeys) -> None:
    class Down:
        def pipeline(self, **_kw: object) -> object:
            raise RedisDown("down")

    await index.set_checkin(Down(), keys, uuid4(), DUE)  # type: ignore[arg-type]
    assert index.take_reconcile_request() is True
    assert index.take_reconcile_request() is False


async def test_a_failing_job_goes_back_unless_moved_or_too_old(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys
) -> None:
    user, a, b = uuid4(), uuid4(), uuid4()
    job: Any = {"type": "nudge.fire", "user_id": str(user), "due": int(T)}
    await index.retry_later(fake_redis, keys, {**job, "commitment_id": str(a)}, now=T + 5)
    await index.sync(fake_redis, keys, user, [NudgeEntry(b, DUE + timedelta(hours=1))])
    await index.retry_later(fake_redis, keys, {**job, "commitment_id": str(b)}, now=T + 5)
    await index.retry_later(fake_redis, keys, {**job, "type": "checkin.fire"}, now=T + 7 * 3600)
    entries = await cast(Any, fake_redis).zrange(keys.nudge_due(), 0, -1, withscores=True)
    assert entries == [(f"c:{user}:{a}", T), (f"c:{user}:{b}", T + 3600)]


async def test_ticker_dispatches_reconciles_and_survives_errors(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys, monkeypatch: pytest.MonkeyPatch
) -> None:
    stop, calls = asyncio.Event(), {"reconcile": 0, "dispatch": 0}

    async def reconcile(*_a: object) -> int:
        calls["reconcile"] += 1
        if calls["reconcile"] == 1:
            index.request_reconcile()  # asked again while this one fails
            raise OSError("neon asleep")
        return 0

    async def dispatch(*_a: object, **_kw: object) -> int:
        calls["dispatch"] += 1
        if calls["dispatch"] == 1:
            raise RedisDown("blip")
        if calls["dispatch"] == 4:
            stop.set()
        return 0

    @asynccontextmanager
    async def scope() -> AsyncGenerator[Any]:
        yield object()

    monkeypatch.setattr(index, "reconcile", reconcile)
    monkeypatch.setattr(index, "dispatch_due", dispatch)
    await asyncio.wait_for(run_ticker(fake_redis, keys, scope, stop, interval=0.001), 5)
    assert calls == {"reconcile": 2, "dispatch": 4}  # then not again for a day


async def test_ticker_stops_at_once(fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys) -> None:
    stop = asyncio.Event()
    task = asyncio.create_task(run_ticker(fake_redis, keys, None, stop, interval=60))
    await asyncio.sleep(0.05)
    stop.set()
    await asyncio.wait_for(task, 1)
