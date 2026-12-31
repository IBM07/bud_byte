"""Tell the user what became of a request, through the job queue: a Telegram outage or a
restart must not leave them wondering."""

from __future__ import annotations

from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol
from uuid import UUID

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from budbyte_api.desktop import store
from budbyte_api.models import DesktopAction
from budbyte_api.queue import Job, Lane, enqueue
from budbyte_api.redis_keys import RedisKeys
from budbyte_api.telegram.client import TelegramRefusedError

log = structlog.get_logger()

TOLD_TTL_SECONDS = 24 * 3600


class Sender(Protocol):
    async def send_message(
        self, chat_id: int, text: str, *, buttons: list[list[tuple[str, str]]] | None = None
    ) -> Any: ...

    async def edit_message_text(
        self,
        chat_id: int,
        message_id: int,
        text: str,
        *,
        buttons: list[list[tuple[str, str]]] | None = None,
    ) -> Any: ...


class Thread(Protocol):
    async def append_buddy_turn(
        self, user_id: str, *, turn_id: str, text: str, channel: str, at: datetime
    ) -> None: ...


@dataclass(frozen=True, slots=True)
class TellContext:
    scope: Callable[[], AbstractAsyncContextManager[AsyncSession]]
    redis: Any
    keys: RedisKeys
    tg: Sender
    thread: Thread | None
    now: Callable[[], datetime]


def job(action: DesktopAction, text: str, *, fresh: bool = False) -> Job:
    """``fresh``: a new message instead of an edited one, so the phone makes a sound."""
    return {
        "type": "desktop.tell",
        "user_id": str(action.user_id),
        "action_id": str(action.id),
        "status": action.status,
        "text": text,
        "fresh": fresh,
    }


async def later(
    redis: Any, keys: RedisKeys, action: DesktopAction, text: str, *, fresh: bool = False
) -> None:
    await enqueue(redis, keys, Lane.INTERACTIVE, job(action, text, fresh=fresh))


async def tell(ctx: TellContext, job: Job) -> None:
    """At-least-once like every job: a retry never messages twice, and the chat turn has a
    fixed id."""
    user_id, action_id = UUID(str(job["user_id"])), UUID(str(job["action_id"]))
    text, status = str(job["text"]), str(job["status"])
    async with ctx.scope() as db:
        action = await store.get(db, user_id, action_id)
    if action is None:
        return
    told = ctx.keys.desktop_told(str(action_id), status)
    if action.chat_id is not None and not await ctx.redis.exists(told):
        await _message(
            ctx.tg, action.chat_id, None if job.get("fresh") else action.message_id, text
        )
        await ctx.redis.set(told, "1", ex=TOLD_TTL_SECONDS)
    if ctx.thread is not None:
        await ctx.thread.append_buddy_turn(
            str(user_id),
            turn_id=f"desktop-{action_id}-{status}",
            text=text,
            channel=action.channel,
            at=ctx.now(),
        )


async def _message(tg: Sender, chat_id: int, message_id: int | None, text: str) -> None:
    try:
        if message_id is not None:
            try:
                await tg.edit_message_text(chat_id, message_id, text)
                return
            except TelegramRefusedError:  # deleted, or too old to change
                log.info("desktop.edit_refused")
        await tg.send_message(chat_id, text)
    except TelegramRefusedError:  # blocked the bot, say: the chat thread still shows it
        log.warning("desktop.telegram_refused")
