"""BUDBYTE_INPROCESS_WORKER: the api runs the worker loop itself (Render free has no workers)."""

import asyncio

import fakeredis
import pytest
from asgi_lifespan import LifespanManager
from pydantic import ValidationError

from budbyte_api import worker
from budbyte_api.main import create_app
from budbyte_api.queue import Job, Lane, enqueue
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
    settings: Settings, fake_redis: fakeredis.FakeAsyncRedis, monkeypatch: pytest.MonkeyPatch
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
        await enqueue(fake_redis, Lane.INTERACTIVE, {"type": "tg.message", "chat_id": 1})
        await asyncio.wait_for(handled.wait(), 5)
    assert seen == [{"type": "tg.message", "chat_id": 1}]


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
    async with LifespanManager(app):
        pass
    assert await fake_redis.ping()  # pyright: ignore[reportUnknownMemberType]
