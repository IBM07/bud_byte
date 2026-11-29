"""Background worker: drains Redis job lanes."""

from __future__ import annotations

import asyncio
import contextlib
import signal
import time
import uuid
from collections.abc import Awaitable, Callable
from datetime import datetime
from functools import partial

import sentry_sdk
import structlog
from redis.asyncio import Redis
from redis.exceptions import RedisError

from budbyte_api.db import db_now as engine_now
from budbyte_api.db import make_engine
from budbyte_api.logging import configure_logging
from budbyte_api.observability import init_sentry
from budbyte_api.queue import (
    HEARTBEAT_SECONDS,
    REAP_EVERY_SECONDS,
    Claimed,
    Consumer,
    Job,
    reap,
)
from budbyte_api.redis_conn import close, redis_from_url
from budbyte_api.redis_keys import RedisKeys
from budbyte_api.settings import Settings, secret
from budbyte_api.telegram.client import TelegramClient

log = structlog.get_logger()

MAX_ATTEMPTS = 3
REDIS_RETRY_SECONDS = 1.0

DbNow = Callable[[], Awaitable[datetime]] | None
Handler = Callable[[Job], Awaitable[None]]


async def handle_job(job: Job, *, tg: TelegramClient, db_now: DbNow) -> None:
    kind = job.get("type")
    if kind == "tg.message":
        await _pong(job, tg=tg, db_now=db_now)
    else:
        log.warning("worker.unknown_job", type=kind)


async def _pong(job: Job, *, tg: TelegramClient, db_now: DbNow) -> None:
    """Phase 1 smoke path: prove Telegram -> api -> Redis -> worker -> Postgres -> Telegram."""
    try:
        if db_now is None:
            raise RuntimeError("database not configured")
        now = await db_now()
        text = f"pong 🏓\nDB time: {now.isoformat()}"
    except Exception as exc:
        log.warning("worker.db_unavailable", error=type(exc).__name__)
        text = "pong 🏓\n(database unavailable)"
    await tg.send_message(int(job["chat_id"]), text)


async def process_one(
    consumer: Consumer,
    *,
    handler: Handler,
    block_seconds: float,
    stop: asyncio.Event | None = None,
) -> None:
    """Claim one job and run it. Never raises: the worker loop must survive anything.

    Delivery is at-least-once: the job sits in the worker's processing list until the handler
    finishes. Failed jobs are retried on their lane up to ``MAX_ATTEMPTS`` times.
    ``stop`` ends an idle wait at once, and a job claimed after it is set goes back to the
    front of its lane instead of starting. If that hand-back fails, the reaper recovers it.
    """
    try:
        claimed = await _claim_unless_stopped(consumer, block_seconds, stop)
    except ValueError:
        log.error("worker.bad_payload_dropped")
        return
    except (RedisError, OSError) as exc:
        log.warning("worker.redis_unavailable", error=type(exc).__name__)
        await asyncio.sleep(REDIS_RETRY_SECONDS)
        return
    if claimed is None:
        return
    job = claimed.job
    if stop is not None and stop.is_set():
        await _release(consumer, claimed)
        return
    try:
        await handler(job)
    except asyncio.CancelledError:
        # Shutdown ran out of grace mid-job: hand the job back instead of dropping it.
        await asyncio.shield(_release(consumer, claimed))
        raise
    except Exception as exc:
        sentry_sdk.capture_exception(exc)
        attempts = int(job.get("_attempts", 0)) + 1
        try:
            if attempts < MAX_ATTEMPTS:
                log.warning("worker.job_retry", type=job.get("type"), attempt=attempts)
                await consumer.retry(claimed, {**job, "_attempts": attempts})
            else:
                log.exception("worker.job_dropped", type=job.get("type"), attempts=attempts)
                await consumer.ack(claimed)
        except (RedisError, OSError):
            # Still in the processing list: recovered when this worker stops or is reaped.
            log.exception("worker.job_requeue_failed", type=job.get("type"))
        return
    try:
        await consumer.ack(claimed)
    except (RedisError, OSError):
        log.exception("worker.job_ack_failed", type=job.get("type"))


async def _claim_unless_stopped(
    consumer: Consumer, block_seconds: float, stop: asyncio.Event | None
) -> Claimed | None:
    if stop is None:
        return await consumer.next(block_seconds)
    if stop.is_set():
        return None
    take = asyncio.ensure_future(consumer.next(block_seconds))
    halt = asyncio.ensure_future(stop.wait())
    try:
        await asyncio.wait({take, halt}, return_when=asyncio.FIRST_COMPLETED)
    except asyncio.CancelledError:
        # asyncio.wait never cancels its inputs: stop the wait so it can't swallow a job,
        # and hand back a job it already claimed. The caller's cancellation still propagates.
        if take.done() and not take.cancelled() and take.exception() is None:
            got = take.result()
            if got is not None:
                await _release(consumer, got)
        else:
            take.cancel()
        raise
    finally:
        halt.cancel()
    if take.done():
        return take.result()  # a job that landed with the stop is returned, not dropped
    take.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await take
    return None


async def _release(consumer: Consumer, claimed: Claimed) -> None:
    # Logged first: if shutdown abandons this hand-back, "returning" without a matching
    # "returned" names the job whose return is unconfirmed (the reaper then recovers it).
    log.info("worker.job_returning", lane=claimed.lane.value, type=claimed.job.get("type"))
    try:
        await consumer.release(claimed)
        log.info("worker.job_returned_on_shutdown", type=claimed.job.get("type"))
    except (RedisError, OSError):
        log.exception("worker.job_return_failed", type=claimed.job.get("type"))


async def maintain_once(consumer: Consumer, last_reap: float, now: Callable[[], float]) -> float:
    """Heartbeat, and reap stale workers when due. Returns the (possibly new) last-reap time."""
    await consumer.heartbeat()
    t = now()
    if t - last_reap >= REAP_EVERY_SECONDS:
        await reap(consumer.redis, consumer.keys, now=now)
        return t
    return last_reap


async def _maintain(consumer: Consumer, stop: asyncio.Event) -> None:
    """Background loop: keeps this worker's heartbeat fresh (even mid-job) and runs the reaper."""
    last_reap = 0.0
    while not stop.is_set():
        try:
            last_reap = await maintain_once(consumer, last_reap, time.time)
        except (RedisError, OSError) as exc:
            log.warning("worker.maintenance_failed", error=type(exc).__name__)
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), HEARTBEAT_SECONDS)


async def run_worker(
    settings: Settings,
    stop: asyncio.Event,
    *,
    redis: Redis | None = None,
    keys: RedisKeys | None = None,
) -> None:
    """Drain job lanes until ``stop`` is set. A passed-in ``redis`` stays open for its owner."""
    token = secret(settings.telegram_bot_token)
    if not token:
        raise RuntimeError("BUDBYTE_TELEGRAM_BOT_TOKEN is required for the worker")
    block_seconds = settings.worker_block_seconds
    own_redis = redis is None
    if redis is None:
        redis = redis_from_url(secret(settings.redis_url) or "", block_seconds=block_seconds)
    keys = keys or RedisKeys(settings.redis_key_prefix)
    db_url = secret(settings.database_url)
    engine = make_engine(db_url) if db_url else None
    db_now = partial(engine_now, engine) if engine is not None else None
    worker_id = uuid.uuid4().hex
    consumer = Consumer(redis, keys, worker_id)

    log.info("worker.started", block_seconds=block_seconds, worker_id=worker_id)
    maintainer: asyncio.Task[None] | None = None
    try:
        async with TelegramClient(token) as tg:

            async def handler(job: Job) -> None:
                await handle_job(job, tg=tg, db_now=db_now)

            try:
                await consumer.heartbeat()  # the reaper must know us before our first claim
            except (RedisError, OSError) as exc:
                log.warning("worker.heartbeat_failed", error=type(exc).__name__)
            maintainer = asyncio.create_task(_maintain(consumer, stop))
            while not stop.is_set():
                await process_one(consumer, handler=handler, block_seconds=block_seconds, stop=stop)
    finally:
        if maintainer is not None:
            maintainer.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await maintainer
        try:
            returned = await asyncio.shield(consumer.release_all())
            await consumer.deregister()
            if returned:
                log.info("worker.processing_returned", jobs=returned)
        except (RedisError, OSError):
            log.exception("worker.release_all_failed")  # the reaper recovers them
        if own_redis:
            await close(redis)
        if engine is not None:
            await engine.dispose()
        log.info("worker.stopped")


def main() -> None:
    settings = Settings()
    configure_logging(settings.log_level, json=settings.environment != "development")
    init_sentry(settings)

    async def _run() -> None:
        stop = asyncio.Event()
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                loop.add_signal_handler(sig, stop.set)
            except NotImplementedError:  # Windows dev machines
                signal.signal(sig, lambda _signum, _frame: stop.set())  # pyright: ignore[reportUnknownLambdaType, reportUnknownArgumentType]
        await run_worker(settings, stop)

    asyncio.run(_run())
