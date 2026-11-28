"""FastAPI application factory."""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import sentry_sdk
import structlog
from fastapi import FastAPI
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from budbyte_api import __version__
from budbyte_api.db import make_engine
from budbyte_api.logging import configure_logging
from budbyte_api.migrate import run_migrations
from budbyte_api.observability import init_sentry
from budbyte_api.redis_conn import close, ping, redis_from_url
from budbyte_api.routes import health, telegram
from budbyte_api.settings import Settings, secret
from budbyte_api.worker import run_worker

log = structlog.get_logger()

# Time a running job gets to finish on shutdown before the worker task is cancelled.
WORKER_SHUTDOWN_GRACE_SECONDS = 20.0


def create_app(
    settings: Settings | None = None,
    *,
    redis: Redis | None = None,
    engine: AsyncEngine | None = None,
) -> FastAPI:
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
        configure_logging(settings.log_level, json=settings.environment != "development")
        init_sentry(settings)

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
        app.state.engine = eng
        app.state.readiness_checks = {
            "database": check_db if eng is not None else None,
            "redis": check_redis,
        }
        worker_stop = asyncio.Event()
        worker_task: asyncio.Task[None] | None = None
        if settings.inprocess_worker:
            # The worker builds its own Redis client (its socket timeout must outlast the
            # idle wait) unless a test injected one.
            worker_task = asyncio.create_task(run_worker(settings, worker_stop, redis=redis))
            worker_task.add_done_callback(_report_worker_exit)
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
            if worker_task is not None:
                await _stop_worker(worker_task, worker_stop)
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
    return app


def _report_worker_exit(task: asyncio.Task[None]) -> None:
    if task.cancelled():
        return
    exc = task.exception()
    if exc is not None:
        sentry_sdk.capture_exception(exc)
        log.error("api.inprocess_worker_crashed", error=type(exc).__name__)


async def _stop_worker(task: asyncio.Task[None], stop: asyncio.Event) -> None:
    stop.set()  # ends an idle wait at once; a running job gets the grace period
    try:
        await asyncio.wait_for(asyncio.shield(task), WORKER_SHUTDOWN_GRACE_SECONDS)
    except TimeoutError:
        log.warning("api.inprocess_worker_cancelled")
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
    except Exception:  # already reported to Sentry by _report_worker_exit
        log.debug("api.inprocess_worker_exit_reported")


def app_factory() -> FastAPI:
    """Entry point for ``uvicorn --factory``."""
    return create_app()
