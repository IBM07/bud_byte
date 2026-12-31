"""Background worker: drains Redis job lanes."""

from __future__ import annotations

import asyncio
import contextlib
import signal
import uuid
from collections.abc import Awaitable, Callable, Sequence
from datetime import UTC, datetime
from functools import partial

import sentry_sdk
import structlog
from redis.asyncio import Redis
from redis.exceptions import RedisError

from budbyte_api.chat.factory import build_chat_service
from budbyte_api.chat.forget import forget_memories
from budbyte_api.chat.service import ChatService, TurnBusy
from budbyte_api.chat.telegram_reply import reply_to_message
from budbyte_api.commitments.capture import FoundTodo, capture
from budbyte_api.db import db_now as engine_now
from budbyte_api.db import make_engine, session_scope
from budbyte_api.desktop.service import DesktopService
from budbyte_api.desktop.tell import TellContext, tell
from budbyte_api.logging import configure_logging
from budbyte_api.memory.jobs import handle_ingest
from budbyte_api.memory.types import OnTodos
from budbyte_api.nudges import index
from budbyte_api.nudges.fire import FireContext, fire_checkin, fire_nudge
from budbyte_api.nudges.ticker import run_ticker
from budbyte_api.observability import init_sentry
from budbyte_api.queue import (
    MAX_ATTEMPTS,
    Claimed,
    Consumer,
    Job,
    Lane,
    enqueue,
)
from budbyte_api.redis_conn import close, redis_from_url
from budbyte_api.redis_keys import RedisKeys
from budbyte_api.settings import Settings, secret
from budbyte_api.telegram.client import TelegramClient
from budbyte_api.telegram.commands import (
    CommandContext,
    commitment_service,
    handle_callback,
    handle_command,
)
from budbyte_api.telegram.todo_notes import note_added

log = structlog.get_logger()

REDIS_RETRY_SECONDS = 1.0
# Each wait is up to HIDE_WAIT_S: together about two minutes, more than any reply or lock lasts.
FORGET_WAITS = 15

DbNow = Callable[[], Awaitable[datetime]] | None
Handler = Callable[[Job], Awaitable[None]]


# The numbers and ids each job can't do without.
NEEDS: dict[str, tuple[str, ...]] = {
    "nudge.fire": ("user_id", "commitment_id", "due"),
    "checkin.fire": ("user_id", "due"),
    "memory.ingest": ("user_id",),
    "memory.forget": ("user_id", "id"),
    "episode.summarize": ("user_id", "episode_id"),
    "profile.propose": ("user_id",),
    "desktop.tell": ("user_id", "action_id"),
    "desktop.overdue": ("user_id",),
}


def _broken_field(job: Job) -> str | None:
    """The first field this job needs that is missing or unreadable."""
    for name in NEEDS.get(str(job.get("type")), ()):
        try:
            int(job[name]) if name == "due" else uuid.UUID(str(job[name]))
        except (KeyError, TypeError, ValueError):
            return name
    return None


async def handle_job(job: Job, *, ctx: CommandContext, chat: ChatService | None = None) -> None:
    kind = job.get("type")
    broken = _broken_field(job)
    if broken is not None:  # another try can't mend it
        log.error("worker.bad_job_dropped", type=kind, field=broken)
        return
    owner = job.get("user_id")
    if owner and await ctx.redis.exists(ctx.keys.account_deleted(str(owner))):
        log.info("worker.account_deleted", type=kind)
        return
    if kind == "tg.message":
        if await handle_command(ctx, job):
            return
        await reply_to_message(ctx, chat, job)
    elif kind == "tg.callback":
        await handle_callback(ctx, job)
    elif kind in ("nudge.fire", "checkin.fire"):
        await _fire(ctx, chat, job)
    elif kind in ("desktop.tell", "desktop.overdue"):
        await _desktop(ctx, chat, job)
    elif kind == "memory.ingest":
        await _ingest(ctx, chat, job)
    elif kind == "memory.forget":
        await _forget(ctx, chat, job)
    elif kind == "episode.summarize":
        await _summarize_episode(chat, job)
    elif kind == "profile.propose":
        await _propose_profile(chat, job)
    else:
        log.warning("worker.unknown_job", type=kind)


async def _fire(ctx: CommandContext, chat: ChatService | None, job: Job) -> None:
    if ctx.session_scope is None:
        log.warning("worker.database_unavailable", type=job.get("type"))
        return
    fire = FireContext(
        ctx.session_scope, ctx.redis, ctx.keys, ctx.tg, chat, lambda: datetime.now(UTC)
    )
    try:
        await (fire_nudge if job.get("type") == "nudge.fire" else fire_checkin)(fire, job)
    except Exception:
        if int(job.get("_attempts", 0)) + 1 >= MAX_ATTEMPTS:  # about to be dropped
            await index.retry_later(ctx.redis, ctx.keys, job, now=fire.now().timestamp())
        raise


async def _desktop(ctx: CommandContext, chat: ChatService | None, job: Job) -> None:
    if ctx.session_scope is None:
        log.warning("worker.database_unavailable", type=job.get("type"))
        return

    def now() -> datetime:
        return datetime.now(UTC)

    if job.get("type") == "desktop.tell":
        await tell(TellContext(ctx.session_scope, ctx.redis, ctx.keys, ctx.tg, chat, now), job)
        return
    access = ctx.settings.desktop_access
    desk = DesktopService(ctx.session_scope, ctx.redis, ctx.keys, access, now)
    await desk.overdue(uuid.UUID(str(job["user_id"])))


async def _ingest(ctx: CommandContext, chat: ChatService | None, job: Job) -> None:
    memory = chat.memory if chat is not None else None
    if memory is None:
        log.warning("worker.memory_unavailable", type="memory.ingest")
        return
    await handle_ingest(job, memory, ctx.redis, ctx.keys, _todo_catcher(ctx, job))


def _todo_catcher(ctx: CommandContext, job: Job) -> OnTodos | None:
    """Adds the to-dos an ordinary message held, then says so on its Telegram reply."""
    todos = commitment_service(ctx)
    if todos is None:
        return None
    user_id = uuid.UUID(str(job["user_id"]))
    tz = str(job.get("timezone") or "UTC")
    at = datetime.fromisoformat(str(job["at"])) if job.get("at") else datetime.now(UTC)

    async def on_todos(found: Sequence[FoundTodo]) -> None:
        rows = await capture(
            todos,
            user_id,
            found,
            text=str(job.get("text") or ""),
            channel=str(job.get("channel") or "web"),
            message_id=str(job["message_id"]) if job.get("message_id") else None,
            at=at,
            tz=tz,
        )
        if not rows or not job.get("reply_id"):
            return
        timed = any(row.due_kind == "datetime" for row in rows)
        await note_added(
            ctx.tg,
            ctx.redis,
            ctx.keys,
            str(job["reply_id"]),
            rows,
            datetime.now(UTC),
            tz,
            zone_hint=timed and await todos.zone_unconfirmed(user_id),
        )

    return on_todos


async def _forget(ctx: CommandContext, chat: ChatService | None, job: Job) -> None:
    """A delete the website could not wait for. While a reply is being written it goes back in
    line, for longer than an ordinary job: the user was told it is gone."""
    memory = chat.memory if chat is not None else None
    if chat is None or memory is None:
        log.warning("worker.memory_unavailable", type="memory.forget")
        return
    try:
        await forget_memories(
            chat, memory, uuid.UUID(str(job["user_id"])), [uuid.UUID(str(job["id"]))]
        )
    except TurnBusy:
        waits = int(job.get("_waits", 0)) + 1
        if waits > FORGET_WAITS:
            raise
        await enqueue(ctx.redis, ctx.keys, Lane.INTERACTIVE, {**job, "_waits": waits})


async def _summarize_episode(chat: ChatService | None, job: Job) -> None:
    memory = chat.memory if chat is not None else None
    if memory is None:
        log.warning("worker.memory_unavailable", type="episode.summarize")
        return
    await memory.episodes.summarize(
        uuid.UUID(str(job["user_id"])), uuid.UUID(str(job["episode_id"]))
    )


async def _propose_profile(chat: ChatService | None, job: Job) -> None:
    memory = chat.memory if chat is not None else None
    if memory is None:
        log.warning("worker.memory_unavailable", type="profile.propose")
        return
    await memory.profiles.propose(uuid.UUID(str(job["user_id"])))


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
        async with consumer.keepalive():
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


async def run_worker(
    settings: Settings,
    stop: asyncio.Event,
    *,
    redis: Redis | None = None,
    keys: RedisKeys | None = None,
    chat: ChatService | None = None,
) -> None:
    """Drain job lanes until ``stop`` is set. A passed-in ``redis`` or ``chat`` stays open for
    its owner; without ``chat`` the worker builds (and closes) its own."""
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
    close_chat: Callable[[], Awaitable[None]] | None = None
    ticker: asyncio.Task[None] | None = None

    log.info("worker.started", block_seconds=block_seconds, worker_id=worker_id)
    try:
        if chat is None:
            chat, close_chat = await build_chat_service(settings, redis, keys, engine)
        async with TelegramClient(token) as tg:
            scope = session_scope(engine) if engine is not None else None
            ctx = CommandContext(
                tg=tg,
                redis=redis,
                keys=keys,
                settings=settings,
                session_scope=scope,
                db_now=db_now,
                memory=getattr(chat, "memory", None),
                chat=chat,
            )

            async def handler(job: Job) -> None:
                await handle_job(job, ctx=ctx, chat=chat)

            ticker = asyncio.create_task(run_ticker(redis, keys, scope, stop))
            while not stop.is_set():
                await process_one(consumer, handler=handler, block_seconds=block_seconds, stop=stop)
    finally:
        if ticker is not None:
            ticker.cancel()  # before the connections it uses are closed
            await asyncio.wait({ticker})
        if close_chat is not None:
            try:
                await close_chat()
            except Exception:
                log.exception("worker.chat_close_failed")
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

    from budbyte_api import aio

    aio.run(_run())
