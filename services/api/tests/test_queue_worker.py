import asyncio
import json
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import fakeredis
import httpx
import pytest
import respx
from pydantic import SecretStr
from redis.asyncio import Redis

from budbyte_api.queue import (
    MAX_REDELIVERIES,
    STALE_AFTER_SECONDS,
    TICK_SECONDS,
    Claimed,
    Consumer,
    Job,
    Lane,
    enqueue,
    reap,
)
from budbyte_api.redis_keys import RedisKeys
from budbyte_api.settings import Settings
from budbyte_api.telegram.client import TelegramClient
from budbyte_api.telegram.commands import CommandContext
from budbyte_api.worker import MAX_ATTEMPTS, handle_job, process_one

from .conftest import stored_keys


class Clock:
    def __init__(self, t: float = 1_000.0) -> None:
        self.t = t

    def __call__(self) -> float:
        return self.t


async def _lane_types(r: Redis, keys: RedisKeys, lane: Lane) -> list[str]:
    raw = await r.lrange(keys.queue(lane.value), 0, -1)  # type: ignore[misc]
    return [json.loads(x)["type"] for x in raw]


async def _processing_types(r: Redis, keys: RedisKeys, worker_id: str) -> list[str]:
    raw = await r.lrange(keys.processing(worker_id), 0, -1)  # type: ignore[misc]
    return [json.loads(x)["type"] for x in raw]


async def _noop(*_a: object, **_k: object) -> None:
    return None


async def test_claim_respects_lane_priority(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys
) -> None:
    await enqueue(fake_redis, keys, Lane.EVAL, {"type": "e"})
    await enqueue(fake_redis, keys, Lane.INGEST, {"type": "g"})
    await enqueue(fake_redis, keys, Lane.INTERACTIVE, {"type": "i"})
    await enqueue(fake_redis, keys, Lane.NUDGE, {"type": "n"})
    c = Consumer(fake_redis, keys, "w1")
    got = [await c.next(1) for _ in range(4)]
    assert [g.job["type"] for g in got if g] == ["i", "n", "g", "e"]
    assert [g.lane for g in got if g] == [Lane.INTERACTIVE, Lane.NUDGE, Lane.INGEST, Lane.EVAL]
    assert await c.next(0.05) is None


async def test_claimed_job_stays_in_the_processing_list_until_acked(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys
) -> None:
    await enqueue(fake_redis, keys, Lane.INTERACTIVE, {"type": "a"})
    c = Consumer(fake_redis, keys, "w1")
    claimed = await c.next(1)
    assert claimed is not None
    assert claimed.job == {"type": "a"}  # the lane bookkeeping field is stripped
    assert await _lane_types(fake_redis, keys, Lane.INTERACTIVE) == []
    assert await _processing_types(fake_redis, keys, "w1") == ["a"]
    await c.ack(claimed)
    assert await _processing_types(fake_redis, keys, "w1") == []


async def test_job_landing_on_a_lower_lane_wakes_an_idle_consumer(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys
) -> None:
    c = Consumer(fake_redis, keys, "w1")
    assert await c.next(0.05) is None  # idle: lanes scanned once, then blocked on the wake list
    waiting = asyncio.ensure_future(c.next(25))
    await enqueue(fake_redis, keys, Lane.EVAL, {"type": "late"})
    got = await asyncio.wait_for(waiting, 5)
    assert got is not None
    assert got.job["type"] == "late"


async def test_idle_polls_do_not_rescan_the_lanes(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys
) -> None:
    # Upstash budget: an idle poll must cost one blocking command, not a 4-lane scan.
    clock = Clock()
    c = Consumer(fake_redis, keys, "w1", now=clock)
    scans = 0
    real_lmove = fake_redis.lmove

    async def counting_lmove(*a: object, **k: object) -> object:
        nonlocal scans
        scans += 1
        return await real_lmove(*a, **k)  # type: ignore[arg-type]

    fake_redis.lmove = counting_lmove  # type: ignore[method-assign]
    await c.next(0.05)
    assert scans == len(Lane)  # the first poll scans once
    for _ in range(3):
        await c.next(0.05)
    assert scans == len(Lane)  # further idle polls only block
    clock.t += TICK_SECONDS  # the safety-net rescan covers a lost wake token
    await c.next(0.05)
    assert scans == 2 * len(Lane)


async def test_rescan_finds_a_job_whose_wake_token_was_lost(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys
) -> None:
    clock = Clock()
    c = Consumer(fake_redis, keys, "w1", now=clock)
    assert await c.next(0.05) is None
    await fake_redis.rpush(keys.queue("nudge"), '{"type":"orphan"}')  # type: ignore[misc]
    assert await c.next(0.05) is None
    clock.t += TICK_SECONDS
    got = await c.next(0.05)
    assert got is not None
    assert got.job["type"] == "orphan"
    assert got.lane is Lane.NUDGE


def _ctx(tg: TelegramClient, db_now: Any, keys: RedisKeys) -> CommandContext:
    return CommandContext(
        tg=tg,
        redis=fakeredis.FakeAsyncRedis(),
        keys=keys,
        settings=Settings(environment="test"),
        db_now=db_now,
    )


@respx.mock
async def test_ping_job_replies_pong_with_db_time(keys: RedisKeys) -> None:
    route = respx.post("https://api.telegram.org/bot123:abc/sendMessage").mock(
        return_value=httpx.Response(200, json={"ok": True, "result": {}})
    )
    fixed = datetime(2026, 11, 15, 12, 0, 0, tzinfo=UTC)

    async def db_now() -> datetime:
        return fixed

    async with TelegramClient("123:abc") as tg:
        await handle_job(
            {"type": "tg.message", "chat_id": 42, "text": "/ping"}, ctx=_ctx(tg, db_now, keys)
        )

    assert route.called
    payload = route.calls.last.request.content.replace(b" ", b"")
    assert b'"chat_id":42' in payload
    assert b"pong" in payload
    assert b"2026-11-15T12:00:00" in payload


@respx.mock
async def test_ping_job_still_replies_when_db_is_down(keys: RedisKeys) -> None:
    route = respx.post("https://api.telegram.org/bot123:abc/sendMessage").mock(
        return_value=httpx.Response(200, json={"ok": True, "result": {}})
    )

    async def db_now() -> datetime:
        raise ConnectionError("db down")

    async with TelegramClient("123:abc") as tg:
        await handle_job(
            {"type": "tg.message", "chat_id": 1, "text": "/ping"}, ctx=_ctx(tg, db_now, keys)
        )

    assert b"database unavailable" in route.calls.last.request.content


@pytest.mark.parametrize(
    "job",
    [
        {"type": "memory.ingest", "user_id": "PRIVATE", "text": "PRIVATE"},
        {"type": "memory.forget", "user_id": str(uuid4()), "id": "PRIVATE"},
        {"type": "episode.summarize", "user_id": str(uuid4())},
        {"type": "profile.propose"},
        {"type": "nudge.fire", "user_id": str(uuid4()), "commitment_id": "PRIVATE", "due": 1},
        {"type": "nudge.fire", "user_id": str(uuid4()), "commitment_id": str(uuid4()), "due": "x"},
        {"type": "checkin.fire", "user_id": "PRIVATE", "due": 1},
    ],
)
async def test_a_job_with_a_broken_id_is_dropped_at_once_and_named(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys, settings: Settings, job: Job
) -> None:
    from structlog.testing import capture_logs

    ctx = CommandContext(tg=None, redis=fake_redis, keys=keys, settings=settings)  # type: ignore[arg-type]
    with capture_logs() as logs:
        await handle_job(job, ctx=ctx)  # no error: another try can't mend it
    assert [e["event"] for e in logs] == ["worker.bad_job_dropped"]
    assert logs[0]["type"] == job["type"]
    assert "PRIVATE" not in str(logs)


async def test_unknown_job_type_is_ignored_without_error(keys: RedisKeys) -> None:
    async with TelegramClient("123:abc") as tg:
        await handle_job({"type": "nope"}, ctx=_ctx(tg, None, keys))


async def test_successful_job_is_acked(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys
) -> None:
    await enqueue(fake_redis, keys, Lane.INTERACTIVE, {"type": "ok"})
    c = Consumer(fake_redis, keys, "w1")
    seen: list[Job] = []

    async def handler(job: Job) -> None:
        seen.append(job)

    await process_one(c, handler=handler, block_seconds=1)
    assert seen == [{"type": "ok"}]
    assert await _processing_types(fake_redis, keys, "w1") == []


async def test_failed_job_is_requeued_until_max_attempts(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys
) -> None:
    await enqueue(
        fake_redis, keys, Lane.INTERACTIVE, {"type": "tg.message", "chat_id": 1, "text": "x"}
    )
    c = Consumer(fake_redis, keys, "w1")
    calls = 0

    async def failing(*_a: object, **_k: object) -> None:
        nonlocal calls
        calls += 1
        raise RuntimeError("telegram timeout")

    for _ in range(MAX_ATTEMPTS + 2):
        await process_one(c, handler=failing, block_seconds=0.05)
    assert calls == MAX_ATTEMPTS
    # dropped after MAX_ATTEMPTS, not forever, and nothing is left owned by the worker
    assert await _lane_types(fake_redis, keys, Lane.INTERACTIVE) == []
    assert await _processing_types(fake_redis, keys, "w1") == []


async def test_retry_keeps_the_lane(fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys) -> None:
    await enqueue(fake_redis, keys, Lane.NUDGE, {"type": "n"})
    c = Consumer(fake_redis, keys, "w1")

    async def failing(*_a: object, **_k: object) -> None:
        raise RuntimeError("boom")

    await process_one(c, handler=failing, block_seconds=1)
    assert await _lane_types(fake_redis, keys, Lane.NUDGE) == ["n"]
    assert await _processing_types(fake_redis, keys, "w1") == []


def test_redis_client_has_bounded_socket_timeouts() -> None:
    from budbyte_api.redis_conn import SOCKET_TIMEOUT_MARGIN_SECONDS, redis_from_url

    kwargs = redis_from_url("redis://localhost:6379/0").connection_pool.connection_kwargs
    assert kwargs["socket_connect_timeout"] is not None
    assert kwargs["socket_timeout"] == SOCKET_TIMEOUT_MARGIN_SECONDS > 0


def test_socket_timeout_outlasts_the_worker_block_time() -> None:
    from budbyte_api.redis_conn import SOCKET_TIMEOUT_MARGIN_SECONDS, redis_from_url

    client = redis_from_url("redis://localhost:6379/0", block_seconds=25)
    # Must outlast an empty BLPOP, or every idle poll would raise TimeoutError.
    assert client.connection_pool.connection_kwargs["socket_timeout"] == (
        25 + SOCKET_TIMEOUT_MARGIN_SECONDS
    )


def test_redis_url_cannot_override_the_derived_socket_timeout() -> None:
    from budbyte_api.redis_conn import redis_from_url

    with pytest.raises(ValueError, match="socket_timeout"):
        redis_from_url("redis://localhost:6379/0?socket_timeout=10", block_seconds=25)


async def test_worker_uses_the_configured_block_time(monkeypatch: pytest.MonkeyPatch) -> None:
    from budbyte_api import worker
    from budbyte_api.redis_conn import redis_from_url
    from budbyte_api.settings import Settings

    stop = asyncio.Event()
    seen: list[float] = []
    client_blocks: list[float] = []
    fake = fakeredis.FakeAsyncRedis(decode_responses=True)

    def spy_redis_from_url(url: str, *, block_seconds: float = 0.0) -> Redis:
        client_blocks.append(block_seconds)
        redis_from_url(url, block_seconds=block_seconds)  # still validates the URL/timeout
        return fake

    async def fake_process_one(
        _consumer: object, *, handler: object, block_seconds: float, stop: asyncio.Event
    ) -> None:
        seen.append(block_seconds)
        stop.set()

    monkeypatch.setattr(worker, "redis_from_url", spy_redis_from_url)
    monkeypatch.setattr(worker, "process_one", fake_process_one)
    settings = Settings(
        environment="test",
        telegram_bot_token=SecretStr("123:abc"),
        worker_block_seconds=7,
        _env_file=None,  # pyright: ignore[reportCallIssue]
    )
    await worker.run_worker(settings, stop)
    assert seen == [7]
    assert client_blocks == [7]  # the socket timeout covers the same wait


async def test_shutdown_interrupts_an_idle_wait(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys
) -> None:
    stop = asyncio.Event()

    async def never(*_a: object, **_k: object) -> None:
        raise AssertionError("no job expected")

    c = Consumer(fake_redis, keys, "w1")
    loop = asyncio.get_running_loop()
    loop.call_later(0.05, stop.set)
    # Without the stop handling this blocks for the full 25 s wait.
    await asyncio.wait_for(process_one(c, handler=never, block_seconds=25, stop=stop), 2)


async def test_job_claimed_after_shutdown_goes_back_to_the_front(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys
) -> None:
    stop = asyncio.Event()

    class StopsDuringWait(Consumer):
        async def next(self, block_seconds: float) -> Claimed | None:
            got = await super().next(block_seconds)
            stop.set()  # shutdown starts while the job is in flight
            return got

    c = StopsDuringWait(fake_redis, keys, "w1")
    await enqueue(fake_redis, keys, Lane.INTERACTIVE, {"type": "first"})
    await enqueue(fake_redis, keys, Lane.INTERACTIVE, {"type": "second"})
    handled: list[object] = []

    async def handler(job: Job) -> None:
        handled.append(job)

    await process_one(c, handler=handler, block_seconds=1, stop=stop)
    assert handled == []
    assert await _lane_types(fake_redis, keys, Lane.INTERACTIVE) == ["first", "second"]
    assert await _processing_types(fake_redis, keys, "w1") == []


async def test_cancelling_the_wait_cancels_the_pending_claim(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys
) -> None:
    # fakeredis keeps a cancelled BLPOP alive server-side, so assert on our side: the pending
    # claim must be cancelled. Real redis-py then drops the connection, which aborts the BLPOP.
    started = asyncio.Event()
    claim_cancelled = asyncio.Event()

    class Parked(Consumer):
        async def next(self, block_seconds: float) -> Claimed | None:
            started.set()
            try:
                await asyncio.Event().wait()  # parks until cancelled
            except asyncio.CancelledError:
                claim_cancelled.set()
                raise

    c = Parked(fake_redis, keys, "w1")
    task = asyncio.ensure_future(
        process_one(c, handler=_noop, block_seconds=25, stop=asyncio.Event())
    )
    await started.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    await asyncio.wait_for(claim_cancelled.wait(), 1)


async def test_job_cancelled_mid_handler_goes_back_to_the_front(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys
) -> None:
    await enqueue(fake_redis, keys, Lane.INTERACTIVE, {"type": "slow"})
    c = Consumer(fake_redis, keys, "w1")
    started = asyncio.Event()

    async def slow(*_a: object, **_k: object) -> None:
        started.set()
        await asyncio.Event().wait()  # parks until cancelled

    task = asyncio.ensure_future(
        process_one(c, handler=slow, block_seconds=1, stop=asyncio.Event())
    )
    await started.wait()
    await enqueue(fake_redis, keys, Lane.INTERACTIVE, {"type": "waiting"})  # stays behind "slow"
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert await _lane_types(fake_redis, keys, Lane.INTERACTIVE) == ["slow", "waiting"]
    assert await _processing_types(fake_redis, keys, "w1") == []


async def test_bad_payload_does_not_crash_the_loop(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys
) -> None:
    await fake_redis.rpush(keys.queue("interactive"), "not json")  # type: ignore[misc]
    c = Consumer(fake_redis, keys, "w1")
    await process_one(c, handler=_noop, block_seconds=0.05)  # must not raise
    assert await _processing_types_raw(fake_redis, keys, "w1") == []


async def _processing_types_raw(r: Redis, keys: RedisKeys, worker_id: str) -> list[str]:
    return await r.lrange(keys.processing(worker_id), 0, -1)  # type: ignore[misc,no-any-return]


async def test_job_being_returned_is_logged_before_the_hand_back(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys
) -> None:
    # If shutdown abandons the worker mid hand-back, the log must still name the job.
    from structlog.testing import capture_logs

    from budbyte_api import worker

    parked = asyncio.Event()

    class Hangs(Consumer):
        async def release(self, claimed: Claimed) -> None:
            parked.set()
            await asyncio.Event().wait()

    c = Hangs(fake_redis, keys, "w1")
    claimed = Claimed(Lane.INTERACTIVE, {"type": "slow"}, '{"type":"slow"}')
    with capture_logs() as logs:
        task = asyncio.ensure_future(worker._release(c, claimed))  # pyright: ignore[reportPrivateUsage]
        await parked.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    returning = [e for e in logs if e["event"] == "worker.job_returning"]
    assert returning == [
        {
            "event": "worker.job_returning",
            "log_level": "info",
            "lane": "interactive",
            "type": "slow",
        }
    ]


async def test_failed_hand_back_is_recovered_by_the_reaper(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys
) -> None:
    # Redis down during the hand-back: the job is still in the processing list, not lost.
    from redis.exceptions import ConnectionError as RedisConnectionError

    stop = asyncio.Event()
    clock = Clock()

    class Flaky(Consumer):
        async def next(self, block_seconds: float) -> Claimed | None:
            got = await super().next(block_seconds)
            stop.set()
            return got

        async def release(self, claimed: Claimed) -> None:
            raise RedisConnectionError("down")

    c = Flaky(fake_redis, keys, "w1", now=clock)
    await c.heartbeat()
    await enqueue(fake_redis, keys, Lane.NUDGE, {"type": "keep"})
    await process_one(c, handler=_noop, block_seconds=1, stop=stop)
    assert await _processing_types(fake_redis, keys, "w1") == ["keep"]
    clock.t += STALE_AFTER_SECONDS + 1
    assert await reap(fake_redis, keys, now=clock) == 1
    assert await _lane_types(fake_redis, keys, Lane.NUDGE) == ["keep"]


async def test_reaper_requeues_a_stale_workers_jobs_to_the_front_of_their_lanes(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys
) -> None:
    clock = Clock()
    dead = Consumer(fake_redis, keys, "dead", now=clock)
    await dead.heartbeat()
    await enqueue(fake_redis, keys, Lane.NUDGE, {"type": "n1"})
    await enqueue(fake_redis, keys, Lane.INTERACTIVE, {"type": "i1"})
    await enqueue(fake_redis, keys, Lane.INTERACTIVE, {"type": "i2"})
    assert (await dead.next(1)) is not None  # i1
    assert (await dead.next(1)) is not None  # i2
    assert (await dead.next(1)) is not None  # n1
    await enqueue(fake_redis, keys, Lane.INTERACTIVE, {"type": "i3"})  # arrives after the crash
    assert await _processing_types(fake_redis, keys, "dead") == ["i1", "i2", "n1"]

    clock.t += STALE_AFTER_SECONDS - 1  # not stale yet
    assert await reap(fake_redis, keys, now=clock) == 0
    clock.t += 2
    assert await reap(fake_redis, keys, now=clock) == 3

    assert await _lane_types(fake_redis, keys, Lane.INTERACTIVE) == ["i1", "i2", "i3"]
    assert await _lane_types(fake_redis, keys, Lane.NUDGE) == ["n1"]
    assert await _processing_types(fake_redis, keys, "dead") == []
    assert await fake_redis.zscore(keys.workers(), "dead") is None
    assert await reap(fake_redis, keys, now=clock) == 0  # idempotent


async def test_reaper_leaves_a_live_workers_jobs_alone(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys
) -> None:
    clock = Clock()
    live = Consumer(fake_redis, keys, "live", now=clock)
    await live.heartbeat()
    await enqueue(fake_redis, keys, Lane.INTERACTIVE, {"type": "busy"})
    assert await live.next(1) is not None
    clock.t += STALE_AFTER_SECONDS - 1
    await live.heartbeat()  # a long job: the heartbeat task keeps the worker alive
    clock.t += STALE_AFTER_SECONDS - 1
    assert await reap(fake_redis, keys, now=clock) == 0
    assert await _processing_types(fake_redis, keys, "live") == ["busy"]


async def test_reaper_puts_a_job_without_a_lane_on_interactive(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys
) -> None:
    clock = Clock()
    await fake_redis.zadd(keys.workers(), {"old": clock.t - 1000})  # type: ignore[misc]
    await fake_redis.rpush(keys.processing("old"), '{"type":"legacy"}')  # type: ignore[misc]
    assert await reap(fake_redis, keys, now=clock) == 1
    assert await _lane_types(fake_redis, keys, Lane.INTERACTIVE) == ["legacy"]


async def test_crashed_worker_job_is_redelivered_to_another_worker(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys
) -> None:
    clock = Clock()
    a = Consumer(fake_redis, keys, "a", now=clock)
    await a.heartbeat()
    await enqueue(fake_redis, keys, Lane.INTERACTIVE, {"type": "important"})
    assert await a.next(1) is not None  # worker A claims it, then dies without acking

    b = Consumer(fake_redis, keys, "b", now=clock)
    seen: list[Job] = []

    async def handler(job: Job) -> None:
        seen.append(job)

    clock.t += STALE_AFTER_SECONDS + 1
    await b.heartbeat()
    await process_one(b, handler=handler, block_seconds=1)
    assert seen == [{"type": "important", "_redeliveries": 1}]
    assert await _processing_types(fake_redis, keys, "b") == []


async def test_release_all_returns_everything_a_stopping_worker_still_holds(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys
) -> None:
    c = Consumer(fake_redis, keys, "w1")
    await enqueue(fake_redis, keys, Lane.INTERACTIVE, {"type": "a"})
    await enqueue(fake_redis, keys, Lane.EVAL, {"type": "b"})
    await c.next(1)
    await c.next(1)
    assert await c.release_all() == 2
    assert await _lane_types(fake_redis, keys, Lane.INTERACTIVE) == ["a"]
    assert await _lane_types(fake_redis, keys, Lane.EVAL) == ["b"]


async def test_every_redis_key_carries_the_prefix(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys
) -> None:
    clock = Clock()
    c = Consumer(fake_redis, keys, "w1", now=clock)
    await enqueue(fake_redis, keys, Lane.INTERACTIVE, {"type": "a"})
    await enqueue(fake_redis, keys, Lane.NUDGE, {"type": "b"})
    await c.heartbeat()
    claimed = await c.next(1)
    assert claimed is not None
    found = set(await stored_keys(fake_redis))  # in flight: processing list + workers ZSET
    await c.retry(claimed, {"type": "a", "_attempts": 1})
    other = await c.next(1)
    assert other is not None
    await c.release(other)
    found |= set(await stored_keys(fake_redis))
    assert len(found) >= 5
    assert all(k.startswith(keys.prefix) for k in found), found


class CountingRedis(fakeredis.FakeAsyncRedis):
    """Records the name of every command sent to the server (pipelines excluded)."""

    commands: list[str]

    async def execute_command(self, *args: Any, **options: Any) -> Any:  # pyright: ignore[reportIncompatibleMethodOverride]
        self.commands.append(str(args[0]).upper())
        return await super().execute_command(*args, **options)  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]


async def test_idle_worker_command_budget_and_no_heartbeat_writes(keys: RedisKeys) -> None:
    r = CountingRedis(decode_responses=True)
    r.commands = []
    clock = Clock()
    c = Consumer(r, keys, "w1", now=clock)
    block = 25.0
    periods = int(TICK_SECONDS / block) + 1  # one full tick plus the startup tick
    for _ in range(periods):
        assert await c.next(0.01) is None  # a short real wait stands in for the 25 s BLPOP
        clock.t += block
    counts = {name: r.commands.count(name) for name in set(r.commands)}
    assert counts == {
        "BLPOP": periods,  # the Phase 1 baseline: one blocking poll per block period
        "ZRANGEBYSCORE": 2,  # reaper, startup tick + one 300 s tick
        "LMOVE": 2 * len(Lane),  # lane rescan, same two ticks
    }
    for write in ("ZADD", "ZREM", "LPUSH", "RPUSH", "LREM"):
        assert write not in counts  # an idle worker writes nothing
    assert await stored_keys(r) == []


async def test_worker_is_registered_only_while_it_owns_jobs(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys
) -> None:
    clock = Clock()
    c = Consumer(fake_redis, keys, "w1", now=clock)
    await enqueue(fake_redis, keys, Lane.INTERACTIVE, {"type": "a"})
    claimed = await c.next(1)
    assert claimed is not None
    assert await fake_redis.zscore(keys.workers(), "w1") == clock.t  # heartbeat on claim
    await c.ack(claimed)
    assert await fake_redis.zscore(keys.workers(), "w1") is None  # removed once empty
    assert await c.next(0.01) is None  # draining ends without leaving an entry behind
    assert await fake_redis.zscore(keys.workers(), "w1") is None


async def test_retry_and_release_also_unregister_an_empty_worker(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys
) -> None:
    c = Consumer(fake_redis, keys, "w1")
    await enqueue(fake_redis, keys, Lane.INTERACTIVE, {"type": "a"})
    claimed = await c.next(1)
    assert claimed is not None
    await c.retry(claimed, {"type": "a", "_attempts": 1})
    assert await fake_redis.zscore(keys.workers(), "w1") is None
    claimed = await c.next(1)
    assert claimed is not None
    await c.release(claimed)
    assert await fake_redis.zscore(keys.workers(), "w1") is None


async def test_heartbeat_is_refreshed_while_a_handler_runs(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys
) -> None:
    beats = 0
    refreshed = asyncio.Event()

    class Counting(Consumer):
        async def heartbeat(self) -> None:
            nonlocal beats
            beats += 1
            if beats >= 3:  # claim + two refreshes
                refreshed.set()
            await super().heartbeat()

    c = Counting(fake_redis, keys, "w1", heartbeat_seconds=0.01)
    await enqueue(fake_redis, keys, Lane.INTERACTIVE, {"type": "long"})

    async def handler(_job: Job) -> None:
        await asyncio.wait_for(refreshed.wait(), 5)

    await process_one(c, handler=handler, block_seconds=1)
    assert beats >= 3
    assert await fake_redis.zscore(keys.workers(), "w1") is None


async def test_reaper_counts_redeliveries_and_keeps_the_job_under_the_cap(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys
) -> None:
    clock = Clock()
    for i in range(MAX_REDELIVERIES):
        crashing = Consumer(fake_redis, keys, f"c{i}", now=clock)
        await enqueue_if_empty(fake_redis, keys)
        assert await crashing.next(1) is not None  # claims, then dies
        clock.t += STALE_AFTER_SECONDS + 1
        assert await reap(fake_redis, keys, now=clock) == 1
    raw = await fake_redis.lrange(keys.queue("nudge"), 0, -1)  # type: ignore[misc]
    assert json.loads(raw[0])["_redeliveries"] == MAX_REDELIVERIES


async def enqueue_if_empty(r: fakeredis.FakeAsyncRedis, keys: RedisKeys) -> None:
    if not await r.llen(keys.queue("nudge")):  # type: ignore[misc]
        await enqueue(r, keys, Lane.NUDGE, {"type": "poison", "update_id": 77, "text": "SECRET"})


async def test_job_past_the_redelivery_cap_is_dropped_as_poisoned(
    fake_redis: fakeredis.FakeAsyncRedis,
    keys: RedisKeys,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import sentry_sdk
    from structlog.testing import capture_logs

    messages: list[str] = []
    monkeypatch.setattr(
        sentry_sdk,
        "capture_message",
        lambda msg, *a, **k: messages.append(msg),  # pyright: ignore[reportUnknownLambdaType,reportUnknownArgumentType]
    )
    clock = Clock()
    for i in range(MAX_REDELIVERIES):
        crashing = Consumer(fake_redis, keys, f"c{i}", now=clock)
        await enqueue_if_empty(fake_redis, keys)
        assert await crashing.next(1) is not None
        clock.t += STALE_AFTER_SECONDS + 1
        await reap(fake_redis, keys, now=clock)
    last = Consumer(fake_redis, keys, "last", now=clock)
    assert await last.next(1) is not None  # the 4th claim
    clock.t += STALE_AFTER_SECONDS + 1
    with capture_logs() as logs:
        assert await reap(fake_redis, keys, now=clock) == 0
    assert await _lane_types(fake_redis, keys, Lane.NUDGE) == []
    assert await _processing_types(fake_redis, keys, "last") == []
    assert messages == ["worker.job_poisoned"]
    (entry,) = [e for e in logs if e["event"] == "worker.job_poisoned"]
    assert entry["type"] == "poison"
    assert entry["lane"] == "nudge"
    assert entry["update_id"] == 77
    assert "SECRET" not in json.dumps(entry, default=str)  # never the payload body


async def test_graceful_release_does_not_count_as_a_redelivery(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys
) -> None:
    c = Consumer(fake_redis, keys, "w1")
    await enqueue(fake_redis, keys, Lane.NUDGE, {"type": "n"})
    await c.next(1)
    await c.release_all()
    raw = await fake_redis.lrange(keys.queue("nudge"), 0, -1)  # type: ignore[misc]
    assert "_redeliveries" not in json.loads(raw[0])


class _Episodes:
    def __init__(self) -> None:
        self.calls: list[tuple[object, object]] = []

    async def summarize(self, user_id: object, episode_id: object) -> None:
        self.calls.append((user_id, episode_id))


async def test_episode_summarize_job_goes_to_the_tracker(keys: RedisKeys) -> None:
    import uuid
    from types import SimpleNamespace

    eps = _Episodes()
    chat = SimpleNamespace(memory=SimpleNamespace(episodes=eps))
    uid, eid = uuid.uuid4(), uuid.uuid4()
    async with TelegramClient("123:abc") as tg:
        await handle_job(
            {"type": "episode.summarize", "user_id": str(uid), "episode_id": str(eid)},
            ctx=_ctx(tg, None, keys),
            chat=chat,  # type: ignore[arg-type]
        )
    assert eps.calls == [(uid, eid)]


@pytest.mark.parametrize("memory", [None, "no-chat"])
async def test_episode_summarize_job_is_skipped_without_memory(
    keys: RedisKeys, memory: str | None
) -> None:
    import uuid
    from types import SimpleNamespace

    chat = None if memory else SimpleNamespace(memory=None)
    async with TelegramClient("123:abc") as tg:
        await handle_job(
            {"type": "episode.summarize", "user_id": str(uuid.uuid4()), "episode_id": "x"},
            ctx=_ctx(tg, None, keys),
            chat=chat,  # type: ignore[arg-type]
        )


class _Profiles:
    def __init__(self) -> None:
        self.calls: list[object] = []

    async def propose(self, user_id: object) -> None:
        self.calls.append(user_id)


async def test_profile_propose_job_goes_to_the_service(keys: RedisKeys) -> None:
    import uuid
    from types import SimpleNamespace

    profiles = _Profiles()
    chat = SimpleNamespace(memory=SimpleNamespace(profiles=profiles))
    uid = uuid.uuid4()
    async with TelegramClient("123:abc") as tg:
        await handle_job(
            {"type": "profile.propose", "user_id": str(uid)},
            ctx=_ctx(tg, None, keys),
            chat=chat,  # type: ignore[arg-type]
        )
    assert profiles.calls == [uid]


@pytest.mark.parametrize("memory", [None, "no-chat"])
async def test_profile_propose_job_is_skipped_without_memory(
    keys: RedisKeys, memory: str | None
) -> None:
    import uuid
    from types import SimpleNamespace

    chat = None if memory else SimpleNamespace(memory=None)
    async with TelegramClient("123:abc") as tg:
        await handle_job(
            {"type": "profile.propose", "user_id": str(uuid.uuid4())},
            ctx=_ctx(tg, None, keys),
            chat=chat,  # type: ignore[arg-type]
        )


class _Ingest:
    def __init__(self) -> None:
        self.calls: list[tuple[object, str]] = []

    async def backfill(self, user_id: object, limit: int = 20) -> int:
        return 0

    async def extract_and_store(self, user_id: object, text: str, **_kw: object) -> list[object]:
        self.calls.append((user_id, text))
        return []


async def test_memory_ingest_job_goes_to_the_ingest_handler(keys: RedisKeys) -> None:
    import uuid
    from types import SimpleNamespace

    mem = _Ingest()
    chat = SimpleNamespace(memory=mem)
    uid = uuid.uuid4()
    async with TelegramClient("123:abc") as tg:
        await handle_job(
            {
                "type": "memory.ingest",
                "user_id": str(uid),
                "message_id": "m1",
                "text": "My sister Mia likes tea",
                "channel": "web",
                "trust": "trusted",
                "skip_extract": False,
            },
            ctx=_ctx(tg, None, keys),
            chat=chat,  # type: ignore[arg-type]
        )
    assert mem.calls == [(uid, "My sister Mia likes tea")]


@pytest.mark.parametrize("memory", [None, "no-chat"])
async def test_memory_ingest_job_is_skipped_without_memory(
    keys: RedisKeys, memory: str | None
) -> None:
    import uuid
    from types import SimpleNamespace

    from structlog.testing import capture_logs

    chat = None if memory else SimpleNamespace(memory=None)
    async with TelegramClient("123:abc") as tg:
        with capture_logs() as logs:
            await handle_job(
                {"type": "memory.ingest", "user_id": str(uuid.uuid4()), "text": "x"},
                ctx=_ctx(tg, None, keys),
                chat=chat,  # type: ignore[arg-type]
            )
    assert [e["event"] for e in logs] == ["worker.memory_unavailable"]
    assert logs[0]["type"] == "memory.ingest"
