"""BUDBYTE_INPROCESS_WORKER: the api runs the worker loop itself (Render free has no workers)."""

import asyncio

import fakeredis
import pytest
from asgi_lifespan import LifespanManager
from pydantic import ValidationError

from budbyte_api import worker
from budbyte_api.main import create_app
from budbyte_api.queue import Job, Lane, enqueue
from budbyte_api.redis_keys import RedisKeys
from budbyte_api.settings import Settings


def test_inprocess_worker_is_off_by_default(settings: Settings) -> None:
    assert settings.inprocess_worker is False


def test_inprocess_worker_needs_a_bot_token() -> None:
    with pytest.raises(ValidationError, match="telegram_bot_token"):
        Settings(environment="test", inprocess_worker=True, _env_file=None)  # pyright: ignore[reportCallIssue]


async def test_api_does_not_start_a_worker_when_off(
    settings: Settings, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    app = create_app(settings, redis=fake_redis)
    async with LifespanManager(app):
        assert app.state.worker_task is None


async def test_api_runs_queued_jobs_when_on(
    settings: Settings,
    fake_redis: fakeredis.FakeAsyncRedis,
    keys: RedisKeys,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    handled = asyncio.Event()
    seen: list[Job] = []

    async def fake_handle_job(job: Job, **_kwargs: object) -> None:
        seen.append(job)
        handled.set()

    monkeypatch.setattr(worker, "handle_job", fake_handle_job)
    on = settings.model_copy(update={"inprocess_worker": True, "worker_block_seconds": 1.0})
    app = create_app(on, redis=fake_redis)
    async with LifespanManager(app):
        await enqueue(fake_redis, keys, Lane.INTERACTIVE, {"type": "tg.message", "chat_id": 1})
        await asyncio.wait_for(handled.wait(), 5)
    assert seen == [{"type": "tg.message", "chat_id": 1}]
    assert app.state.keys == keys


async def test_shutdown_stops_the_worker_promptly(
    settings: Settings, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    # 25 s idle wait: shutdown must not wait it out (stop interrupts the BLPOP).
    on = settings.model_copy(update={"inprocess_worker": True, "worker_block_seconds": 25.0})
    app = create_app(on, redis=fake_redis)
    manager = LifespanManager(app, shutdown_timeout=5)
    await manager.__aenter__()
    task = app.state.worker_task
    assert task is not None
    assert not task.done()
    await asyncio.wait_for(manager.__aexit__(None, None, None), 5)
    assert task.done()


async def test_injected_redis_is_left_open_for_its_owner(
    settings: Settings, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    on = settings.model_copy(update={"inprocess_worker": True, "worker_block_seconds": 1.0})
    app = create_app(on, redis=fake_redis)
    closed: list[bool] = []

    async def spy_aclose(*_a: object, **_k: object) -> None:
        closed.append(True)

    fake_redis.aclose = spy_aclose  # type: ignore[method-assign]
    async with LifespanManager(app):
        pass
    assert closed == []


async def test_worker_is_restarted_after_a_crash(
    settings: Settings, fake_redis: fakeredis.FakeAsyncRedis, monkeypatch: pytest.MonkeyPatch
) -> None:
    from budbyte_api import main

    runs: list[int] = []
    second_run = asyncio.Event()

    async def flaky_run_worker(_settings: Settings, stop: asyncio.Event, **_k: object) -> None:
        runs.append(1)
        if len(runs) == 1:
            raise TimeoutError("redis hiccup")  # must not be mistaken for the shutdown deadline
        second_run.set()
        await stop.wait()

    monkeypatch.setattr(main, "run_worker", flaky_run_worker)
    monkeypatch.setattr(main, "WORKER_RESTART_BACKOFF_SECONDS", 0.01)
    on = settings.model_copy(update={"inprocess_worker": True})
    app = create_app(on, redis=fake_redis)
    async with LifespanManager(app, shutdown_timeout=5):
        await asyncio.wait_for(second_run.wait(), 5)
    assert len(runs) == 2


async def test_readyz_reports_a_down_worker(
    settings: Settings, fake_redis: fakeredis.FakeAsyncRedis, monkeypatch: pytest.MonkeyPatch
) -> None:
    import httpx

    from budbyte_api import main

    crashed = asyncio.Event()

    async def broken_run_worker(*_a: object, **_k: object) -> None:
        crashed.set()
        raise RuntimeError("boom")

    monkeypatch.setattr(main, "run_worker", broken_run_worker)
    monkeypatch.setattr(main, "WORKER_RESTART_BACKOFF_SECONDS", 60.0)
    on = settings.model_copy(update={"inprocess_worker": True})
    app = create_app(on, redis=fake_redis)
    async with LifespanManager(app, shutdown_timeout=5):
        await asyncio.wait_for(crashed.wait(), 5)
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
            r = await c.get("/readyz")
    assert r.status_code == 503
    assert r.json()["checks"]["worker"] == "error"


async def test_readyz_reports_a_running_worker(
    settings: Settings, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    import httpx

    on = settings.model_copy(update={"inprocess_worker": True, "worker_block_seconds": 1.0})
    app = create_app(on, redis=fake_redis)
    async with LifespanManager(app, shutdown_timeout=5):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
            r = await c.get("/readyz")
    assert r.json()["checks"]["worker"] == "ok"


async def test_shutdown_gives_up_on_a_worker_stuck_in_cleanup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # After cancel, the worker's cleanup (closing Redis / the db pool) may hang on a dead
    # peer. Shutdown must move on after a bounded wait instead of waiting forever.
    from budbyte_api import main

    monkeypatch.setattr(main, "WORKER_SHUTDOWN_GRACE_SECONDS", 0.01)
    monkeypatch.setattr(main, "WORKER_CANCEL_GRACE_SECONDS", 0.01)
    release = asyncio.Event()

    async def stubborn() -> None:
        while True:
            try:
                await release.wait()
                return
            except asyncio.CancelledError:
                continue  # cleanup that won't finish (swallows the cancel)

    task = asyncio.create_task(stubborn())
    await asyncio.wait_for(main._stop_worker(task, asyncio.Event()), 5)  # pyright: ignore[reportPrivateUsage]
    assert not task.done()
    release.set()
    await task
