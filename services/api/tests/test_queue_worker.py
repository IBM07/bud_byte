from datetime import UTC, datetime
from typing import Any

import fakeredis
import httpx
import pytest
import respx
from pydantic import SecretStr
from redis.asyncio import Redis

from budbyte_api.queue import Job, Lane, dequeue, enqueue
from budbyte_api.telegram.client import TelegramClient
from budbyte_api.worker import handle_job


async def test_dequeue_respects_lane_priority() -> None:
    r = fakeredis.FakeAsyncRedis(decode_responses=True)
    await enqueue(r, Lane.EVAL, {"type": "e"})
    await enqueue(r, Lane.INTERACTIVE, {"type": "i"})
    await enqueue(r, Lane.NUDGE, {"type": "n"})
    order = [(await dequeue(r, block_seconds=1)) for _ in range(3)]
    assert [j["type"] for j in order if j] == ["i", "n", "e"]
    assert await dequeue(r, block_seconds=1) is None


@respx.mock
async def test_tg_message_job_replies_pong_with_db_time() -> None:
    route = respx.post("https://api.telegram.org/bot123:abc/sendMessage").mock(
        return_value=httpx.Response(200, json={"ok": True, "result": {}})
    )
    fixed = datetime(2026, 11, 15, 12, 0, 0, tzinfo=UTC)

    async def db_now() -> datetime:
        return fixed

    async with TelegramClient("123:abc") as tg:
        await handle_job(
            {"type": "tg.message", "chat_id": 42, "text": "ping"}, tg=tg, db_now=db_now
        )

    assert route.called
    sent = route.calls.last.request
    payload = httpx.Request("POST", "x", content=sent.content).read()
    assert b'"chat_id":42' in payload.replace(b" ", b"")
    assert b"pong" in payload
    assert b"2026-11-15T12:00:00" in payload


@respx.mock
async def test_tg_message_job_still_replies_when_db_is_down() -> None:
    route = respx.post("https://api.telegram.org/bot123:abc/sendMessage").mock(
        return_value=httpx.Response(200, json={"ok": True, "result": {}})
    )

    async def db_now() -> datetime:
        raise ConnectionError("db down")

    async with TelegramClient("123:abc") as tg:
        await handle_job({"type": "tg.message", "chat_id": 1, "text": "x"}, tg=tg, db_now=db_now)

    assert b"database unavailable" in route.calls.last.request.content


async def test_unknown_job_type_is_ignored_without_error() -> None:
    async with TelegramClient("123:abc") as tg:
        await handle_job({"type": "nope"}, tg=tg, db_now=None)


async def test_failed_job_is_requeued_until_max_attempts() -> None:
    from budbyte_api.worker import MAX_ATTEMPTS, process_one

    r = fakeredis.FakeAsyncRedis(decode_responses=True)
    await enqueue(r, Lane.INTERACTIVE, {"type": "tg.message", "chat_id": 1, "text": "x"})

    calls = 0

    async def failing(*_a: object, **_k: object) -> None:
        nonlocal calls
        calls += 1
        raise RuntimeError("telegram timeout")

    for _ in range(MAX_ATTEMPTS + 2):
        await process_one(r, handler=failing, block_seconds=0.1)
    assert calls == MAX_ATTEMPTS
    assert await dequeue(r, block_seconds=1) is None  # dropped after MAX_ATTEMPTS, not forever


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
    import asyncio

    from budbyte_api import worker
    from budbyte_api.redis_conn import redis_from_url
    from budbyte_api.settings import Settings

    stop = asyncio.Event()
    seen: list[float] = []
    client_blocks: list[float] = []

    def spy_redis_from_url(url: str, *, block_seconds: float = 0.0) -> Redis:
        client_blocks.append(block_seconds)
        return redis_from_url(url, block_seconds=block_seconds)

    async def fake_process_one(
        _redis: object, *, handler: object, block_seconds: float, stop: asyncio.Event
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


async def test_shutdown_interrupts_an_idle_wait() -> None:
    import asyncio

    from budbyte_api.worker import process_one

    r = fakeredis.FakeAsyncRedis(decode_responses=True)
    stop = asyncio.Event()

    async def never(*_a: object, **_k: object) -> None:
        raise AssertionError("no job expected")

    loop = asyncio.get_running_loop()
    loop.call_later(0.05, stop.set)
    # Without the fix this blocks for the full 25 s wait.
    await asyncio.wait_for(process_one(r, handler=never, block_seconds=25, stop=stop), 2)


async def test_job_taken_after_shutdown_goes_back_to_the_front() -> None:
    import asyncio

    from budbyte_api.worker import process_one

    stop = asyncio.Event()

    class StopsDuringWait(fakeredis.FakeAsyncRedis):
        async def blpop(self, *a: Any, **k: Any) -> Any:  # pyright: ignore[reportIncompatibleMethodOverride]
            got = await super().blpop(*a, **k)  # pyright: ignore[reportUnknownMemberType]
            stop.set()  # shutdown starts while the job is in flight
            return got

    r = StopsDuringWait(decode_responses=True)
    await enqueue(r, Lane.INTERACTIVE, {"type": "first"})
    await enqueue(r, Lane.INTERACTIVE, {"type": "second"})
    handled: list[object] = []

    async def handler(job: Job) -> None:
        handled.append(job)

    await process_one(r, handler=handler, block_seconds=1, stop=stop)
    assert handled == []
    queued = await r.lrange(Lane.INTERACTIVE.key, 0, -1)  # pyright: ignore[reportUnknownMemberType]
    assert queued == ['{"type":"first"}', '{"type":"second"}']  # order kept


async def test_cancelling_the_wait_does_not_leave_a_hidden_consumer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # fakeredis keeps a cancelled BLPOP alive server-side, so assert on our side: the pending
    # dequeue must be cancelled. Real redis-py then drops the connection, which aborts the BLPOP.
    import asyncio

    from budbyte_api import worker

    started = asyncio.Event()
    dequeue_cancelled = asyncio.Event()

    async def slow_dequeue(*_a: object, **_k: object) -> None:
        started.set()
        try:
            await asyncio.Event().wait()  # parks until cancelled
        except asyncio.CancelledError:
            dequeue_cancelled.set()
            raise

    async def never(*_a: object, **_k: object) -> None:
        raise AssertionError("no job expected")

    monkeypatch.setattr(worker, "dequeue_with_lane", slow_dequeue)
    r = fakeredis.FakeAsyncRedis(decode_responses=True)
    task = asyncio.ensure_future(
        worker.process_one(r, handler=never, block_seconds=25, stop=asyncio.Event())
    )
    await started.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    await asyncio.wait_for(dequeue_cancelled.wait(), 1)


async def test_job_cancelled_mid_handler_goes_back_to_the_front() -> None:
    import asyncio

    from budbyte_api.worker import process_one

    r = fakeredis.FakeAsyncRedis(decode_responses=True)
    await enqueue(r, Lane.INTERACTIVE, {"type": "slow"})
    started = asyncio.Event()

    async def slow(*_a: object, **_k: object) -> None:
        started.set()
        await asyncio.Event().wait()  # parks until cancelled

    task = asyncio.ensure_future(
        process_one(r, handler=slow, block_seconds=1, stop=asyncio.Event())
    )
    await started.wait()
    await enqueue(r, Lane.INTERACTIVE, {"type": "waiting"})  # must stay behind "slow"
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    first = await dequeue(r, block_seconds=1)
    second = await dequeue(r, block_seconds=1)
    assert first is not None
    assert second is not None
    assert [first["type"], second["type"]] == ["slow", "waiting"]


async def test_bad_payload_does_not_crash_the_loop() -> None:
    from budbyte_api.worker import process_one

    r = fakeredis.FakeAsyncRedis(decode_responses=True)
    await r.rpush(Lane.INTERACTIVE.key, "not json")  # type: ignore[misc]

    async def ok(*_a: object, **_k: object) -> None:
        return None

    await process_one(r, handler=ok, block_seconds=0.1)  # must not raise


async def test_job_being_returned_is_logged_before_the_requeue(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # If shutdown abandons the worker mid-requeue, the log must still name the job.
    import asyncio

    from structlog.testing import capture_logs

    from budbyte_api import worker

    parked = asyncio.Event()

    async def hanging_requeue(*_a: object, **_k: object) -> None:
        parked.set()
        await asyncio.Event().wait()

    monkeypatch.setattr(worker, "requeue_front", hanging_requeue)
    r = fakeredis.FakeAsyncRedis(decode_responses=True)
    with capture_logs() as logs:
        task = asyncio.ensure_future(
            worker._return_job(r, Lane.INTERACTIVE, {"type": "slow"})  # pyright: ignore[reportPrivateUsage]
        )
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
