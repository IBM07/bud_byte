"""FastAPI application factory."""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import UTC, datetime

import sentry_sdk
import structlog
from fastapi import FastAPI
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from budbyte_api import __version__
from budbyte_api.auth.origin import OriginCheckMiddleware
from budbyte_api.chat.factory import build_chat_service
from budbyte_api.chat.service import ChatService
from budbyte_api.db import make_engine, session_scope
from budbyte_api.desktop.hub import Hub
from budbyte_api.desktop.policy import signing_key
from budbyte_api.llm.factory import build_gateway
from budbyte_api.llm.gateway import Gateway
from budbyte_api.logging import configure_logging
from budbyte_api.migrate import run_migrations
from budbyte_api.observability import init_sentry
from budbyte_api.redis_conn import close, ping, redis_from_url
from budbyte_api.redis_keys import RedisKeys
from budbyte_api.routes import account as account_routes
from budbyte_api.routes import activity as activity_routes
from budbyte_api.routes import auth, health, telegram
from budbyte_api.routes import chat as chat_routes
from budbyte_api.routes import commitments as commitment_routes
from budbyte_api.routes import devices as device_routes
from budbyte_api.routes import episodes as episode_routes
from budbyte_api.routes import internal as internal_routes
from budbyte_api.routes import memory as memory_routes
from budbyte_api.routes import profile as profile_routes
from budbyte_api.routes import settings as settings_routes
from budbyte_api.settings import Settings, secret
from budbyte_api.worker import run_worker

log = structlog.get_logger()

# Time a running job gets to finish on shutdown before the worker task is cancelled.
WORKER_SHUTDOWN_GRACE_SECONDS = 20.0
# Time the cancelled worker gets for its cleanup (closing Redis / the db pool).
WORKER_CANCEL_GRACE_SECONDS = 5.0
# Pause before restarting a crashed in-process worker (doubles per crash, capped).
WORKER_RESTART_BACKOFF_SECONDS = 1.0
WORKER_RESTART_BACKOFF_MAX_SECONDS = 30.0


def _utcnow() -> datetime:
    return datetime.now(UTC)


class WorkerHealth:
    """Whether the in-process worker loop is currently running (for /readyz)."""

    def __init__(self) -> None:
        self.running = False


def create_app(
    settings: Settings | None = None,
    *,
    redis: Redis | None = None,
    engine: AsyncEngine | None = None,
    gateway: Gateway | None = None,
    chat: ChatService | None = None,
) -> FastAPI:
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
        configure_logging(settings.log_level, json=settings.environment != "development")
        init_sentry(settings)

        app.state.desktop_key = signing_key(settings)
        keys = RedisKeys(settings.redis_key_prefix)
        own_redis = redis is None
        r = redis or redis_from_url(secret(settings.redis_url) or "")

        db_url = secret(settings.database_url)
        eng = engine or (make_engine(db_url) if db_url else None)
        if db_url and settings.run_migrations_on_startup:
            await run_migrations(db_url)

        async def check_db() -> None:
            assert eng is not None
            async with eng.connect() as conn:
                await conn.execute(text("SELECT 1"))

        async def check_redis() -> None:
            await ping(r)

        app.state.settings = settings
        app.state.redis = r
        app.state.keys = keys
        app.state.engine = eng
        gw = gateway or build_gateway(settings, r, keys, eng)
        app.state.gateway = gw
        close_chat = None
        if chat is None:
            chat_service, close_chat = await build_chat_service(settings, r, keys, eng, gateway=gw)
        else:
            chat_service = chat
        app.state.chat = chat_service
        app.state.memory = getattr(chat_service, "memory", None)  # test doubles have none
        app.state.readiness_checks = {
            "database": check_db if eng is not None else None,
            "redis": check_redis,
        }
        hub = None
        if app.state.desktop_key is not None and eng is not None:
            hub = Hub(session_scope(eng), r, keys, app.state.desktop_key, now=_utcnow)
            hub.start()
        app.state.hub = hub
        worker_stop = asyncio.Event()
        worker_task: asyncio.Task[None] | None = None
        if settings.inprocess_worker:
            # The worker builds its own Redis client (its socket timeout must outlast the
            # idle wait) unless a test injected one.
            health_state = WorkerHealth()
            supervisor = asyncio.create_task(
                _supervise_worker(settings, worker_stop, redis, keys, health_state, chat_service)
            )
            worker_task = supervisor

            async def check_worker() -> None:
                if supervisor.done() or not health_state.running:
                    raise RuntimeError("in-process worker is not running")

            app.state.readiness_checks["worker"] = check_worker
        app.state.worker_task = worker_task

        log.info(
            "api.started",
            environment=settings.environment,
            version=__version__,
            inprocess_worker=settings.inprocess_worker,
        )
        try:
            yield
        finally:
            if hub is not None:
                await hub.stop()
            if worker_task is not None:
                await _stop_worker(worker_task, worker_stop)
            if close_chat is not None:
                await close_chat()  # the checkpointer pool
            if gateway is None:
                await gw.aclose()
            if own_redis:
                await close(r)
            if eng is not None and engine is None:
                await eng.dispose()

    app = FastAPI(
        title="BudByte API",
        version=__version__,
        lifespan=lifespan,
        docs_url=None if settings.is_prod_like else "/docs",
        redoc_url=None,
    )
    app.include_router(health.router)
    app.include_router(telegram.router)
    app.include_router(internal_routes.router)
    app.include_router(settings_routes.router)
    app.include_router(memory_routes.router)
    app.include_router(profile_routes.router)
    app.include_router(episode_routes.router)
    app.include_router(commitment_routes.router)
    app.include_router(activity_routes.router)
    app.include_router(device_routes.router)
    app.include_router(device_routes.line_router)
    app.include_router(auth.router)
    app.include_router(account_routes.router)
    app.include_router(chat_routes.router)
    app.add_middleware(OriginCheckMiddleware, web_origin=settings.web_origin)
    return app


async def _supervise_worker(
    settings: Settings,
    stop: asyncio.Event,
    redis: Redis | None,
    keys: RedisKeys,
    health_state: WorkerHealth,
    chat: ChatService,
) -> None:
    """Run the worker until ``stop``; restart it with backoff if it crashes."""
    backoff = WORKER_RESTART_BACKOFF_SECONDS
    while not stop.is_set():
        health_state.running = True
        try:
            await run_worker(settings, stop, redis=redis, keys=keys, chat=chat)
        except Exception as exc:
            health_state.running = False
            sentry_sdk.capture_exception(exc)
            log.error("api.inprocess_worker_crashed", error=type(exc).__name__, retry_in=backoff)
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(stop.wait(), backoff)  # stop cuts the pause short
            backoff = min(backoff * 2, WORKER_RESTART_BACKOFF_MAX_SECONDS)
        else:
            backoff = WORKER_RESTART_BACKOFF_SECONDS
    health_state.running = False


async def _stop_worker(task: asyncio.Task[None], stop: asyncio.Event) -> None:
    stop.set()  # ends an idle wait at once; a running job gets the grace period
    # asyncio.wait never raises the task's own error, so a worker TimeoutError can't be
    # mistaken for the grace period running out.
    done, _ = await asyncio.wait({task}, timeout=WORKER_SHUTDOWN_GRACE_SECONDS)
    if not done:
        log.warning("api.inprocess_worker_cancelled")
        task.cancel()  # a job mid-handler is handed back to its lane by process_one
        # Bounded: cleanup can hang on a dead peer. asyncio.wait (not wait_for) so the
        # bound holds even if the task ignores the cancel.
        done, _ = await asyncio.wait({task}, timeout=WORKER_CANCEL_GRACE_SECONDS)
        if not done:
            # A job being handed back may be lost: it is the worker.job_returning entry
            # with no worker.job_returned_on_shutdown after it.
            log.warning(
                "api.inprocess_worker_cleanup_abandoned",
                hint="look for worker.job_returning with no worker.job_returned_on_shutdown",
            )
    elif not task.cancelled() and task.exception() is not None:
        log.error("api.inprocess_worker_failed_on_shutdown")


def app_factory() -> FastAPI:
    """Entry point for ``uvicorn --factory``."""
    return create_app()
