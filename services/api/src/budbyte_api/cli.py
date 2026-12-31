"""Console entry points (see [project.scripts])."""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
import sys
from typing import Any

import structlog

from budbyte_api import aio
from budbyte_api.logging import configure_logging
from budbyte_api.redis_keys import RedisKeys
from budbyte_api.settings import Settings, secret
from budbyte_protocol.messages import MAX_MESSAGE_BYTES

log = structlog.get_logger()


def serve() -> None:
    import uvicorn

    from budbyte_api import aio

    config = uvicorn.Config(
        "budbyte_api.main:app_factory",
        factory=True,
        host="0.0.0.0",  # noqa: S104 - container entrypoint
        port=int(os.environ.get("PORT", "8000")),
        proxy_headers=True,
        forwarded_allow_ips="*",
        log_config=None,
        ws_max_size=MAX_MESSAGE_BYTES,  # only PCs use WebSockets
        loop="none",  # we own the loop (see budbyte_api.aio: Windows needs a selector loop)
    )
    aio.run(uvicorn.Server(config).serve())


def worker() -> None:
    from budbyte_api.worker import main

    main()


def cron() -> None:
    """``budbyte-cron <nightly|maint>``. Phase 1: logged no-ops wired to Northflank cron jobs."""
    settings = Settings()
    configure_logging(settings.log_level)
    job = sys.argv[1] if len(sys.argv) > 1 else ""
    if job not in ("nightly", "maint"):
        print("usage: budbyte-cron <nightly|maint>", file=sys.stderr)
        raise SystemExit(2)
    log.info("cron.run", job=job, note="no-op until Phase 3/7")


def export_openapi() -> None:
    """``budbyte-openapi [path]``: write the OpenAPI schema (used by `just gen`)."""
    from budbyte_api.main import create_app

    app = create_app(Settings(environment="test"))
    schema = json.dumps(app.openapi(), indent=2, sort_keys=True) + "\n"
    if len(sys.argv) > 1:
        with open(sys.argv[1], "w", encoding="utf-8", newline="\n") as fh:
            fh.write(schema)
    else:
        sys.stdout.write(schema)


def set_webhook() -> None:
    """``budbyte-set-webhook <public-base-url>``: point Telegram at this deployment."""
    from budbyte_api.telegram.client import TelegramClient

    settings = Settings()
    if len(sys.argv) < 2:
        print("usage: budbyte-set-webhook https://api.example.com", file=sys.stderr)
        raise SystemExit(2)
    token = secret(settings.telegram_bot_token)
    path = secret(settings.telegram_path_secret)
    header = secret(settings.telegram_webhook_secret)
    if not (token and path and header):
        raise SystemExit("telegram token, path secret and webhook secret must be set")
    url = f"{sys.argv[1].rstrip('/')}/tg/webhook/{path}"

    async def _go() -> None:
        async with TelegramClient(token) as tg:
            await tg.set_webhook(url, header)

    aio.run(_go())
    print("webhook set")


class DevPollRefusedError(RuntimeError):
    pass


def check_dev_poll_allowed(settings: Settings) -> None:
    """Dev-poll shares Redis with production and steals the bot's updates: never in prod."""
    if settings.environment == "production" or settings.redis_key_prefix == "prod:":
        raise DevPollRefusedError(
            "budbyte-dev-poll refuses to run against production "
            "(environment=production or redis_key_prefix=prod:). "
            "Use the dev bot token and the dev: prefix."
        )


async def poll_updates(
    tg: Any, redis: Any, keys: RedisKeys, stop: asyncio.Event, *, wait_seconds: int = 25
) -> int:
    """Long-poll ``getUpdates`` and feed each update to ``ingest_update`` until ``stop``.

    Returns the number of updates ingested. An update that fails to ingest is retried on the
    next poll (the offset only advances past updates that were handled).
    """
    from budbyte_api.routes.telegram import ingest_update

    offset: int | None = None
    ingested = 0
    while not stop.is_set():
        try:
            updates = await tg.get_updates(offset, wait_seconds=wait_seconds)
        except Exception as exc:
            log.warning("dev_poll.get_updates_failed", error=type(exc).__name__)
            await asyncio.sleep(2.0)
            continue
        for update in updates:
            try:
                await ingest_update(redis, keys, update)
            except Exception as exc:
                log.warning("dev_poll.ingest_failed", error=type(exc).__name__)
                await asyncio.sleep(1.0)
                break  # re-poll from this update
            offset = int(update["update_id"]) + 1
            ingested += 1
    return ingested


def dev_poll() -> None:
    """``budbyte-dev-poll``: receive the dev bot's updates by long-polling, no webhook needed."""
    from budbyte_api.redis_conn import close, redis_from_url
    from budbyte_api.telegram.client import TelegramClient

    settings = Settings()
    configure_logging(settings.log_level, json=False)
    try:
        check_dev_poll_allowed(settings)
    except DevPollRefusedError as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(2) from None
    token = secret(settings.telegram_bot_token)
    if not token:
        raise SystemExit("BUDBYTE_TELEGRAM_BOT_TOKEN is required")
    keys = RedisKeys(settings.redis_key_prefix)

    async def _go() -> None:
        redis = redis_from_url(secret(settings.redis_url) or "")
        stop = asyncio.Event()
        try:
            async with TelegramClient(token) as tg:
                await tg.delete_webhook()
                print(
                    f"polling with key prefix {settings.redis_key_prefix!r}; "
                    "run `just dev-worker` to answer. Ctrl+C to stop."
                )
                await poll_updates(tg, redis, keys, stop)
        finally:
            await close(redis)

    with contextlib.suppress(KeyboardInterrupt):
        aio.run(_go())
