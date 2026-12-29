"""/export and /deleteaccount on Telegram (ADR 0010). Text is never logged."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING

import httpx
import structlog

from budbyte_api import repo
from budbyte_api.account.delete import PHRASE, delete_account, is_phrase
from budbyte_api.account.export import (
    EXPORT_LIMIT,
    EXPORT_SCOPE,
    EXPORT_WINDOW,
    build_export,
    file_name,
)
from budbyte_api.auth.rate import allowed
from budbyte_api.chat.service import TurnBusy
from budbyte_api.queue import Job
from budbyte_api.telegram.client import TelegramError

if TYPE_CHECKING:  # commands imports this module, so a runtime import would be circular
    from budbyte_api.telegram.commands import CommandContext

log = structlog.get_logger()

CONFIRM_SECONDS = 300

NO_ACCOUNT = "You don't have a BudByte account, so there is nothing here."
TOO_MANY = "You've had a few of these already. Try again in an hour."
NOT_SENT = "I couldn't send the file. Try again later, or download it in Settings on the website."
EXPORT_CAPTION = "Everything I keep about you. Start with read-me-first.md."
ASK_DELETE = (
    "This deletes your BudByte account for good: memories, to-dos, chats, profile and settings, "
    "here and on the web. Nobody can bring it back.\n\n"
    "I can't erase messages in your own Telegram, or what was already sent to the AI services "
    "that write my replies. Database backups are gone within days.\n\n"
    "Want a copy first? Send /export.\n\n"
    f"To delete everything, send this within 5 minutes:\n{PHRASE}"
)
ASK_FIRST = "Nothing was deleted. To delete your account, send /deleteaccount first."
DELETED = (
    "Your account and everything in it is deleted. If you write to me again, you start with a "
    "new, empty account."
)
BUSY = f"I'm still answering you, so nothing was deleted yet. Send '{PHRASE}' again in a moment."


async def send_export(ctx: CommandContext, job: Job, chat_id: int) -> str | None:
    """Sends the file, or returns what to say instead. None from the caller's view: all done."""
    assert ctx.session_scope is not None
    assert ctx.chat is not None
    async with ctx.session_scope() as db:
        user = await repo.user_by_telegram(db, int(job.get("from_id") or chat_id))
        if user is None:
            return NO_ACCOUNT
        if not await allowed(
            ctx.redis, ctx.keys, EXPORT_SCOPE, str(user.id), EXPORT_LIMIT, window=EXPORT_WINDOW
        ):
            return TOO_MANY
        now = datetime.now(UTC)
        data = await build_export(db, ctx.chat, user, now)
    try:
        await ctx.tg.send_document(chat_id, file_name(now), data, caption=EXPORT_CAPTION)
    except (TelegramError, httpx.HTTPError) as exc:
        # Not retried by the worker: that would build and maybe send it again, and use up the limit.
        log.warning("account.export_not_sent", error=type(exc).__name__)
        return NOT_SENT
    return None


async def ask_delete(ctx: CommandContext, job: Job, chat_id: int) -> str:
    assert ctx.session_scope is not None
    from_id = int(job.get("from_id") or chat_id)
    async with ctx.session_scope() as db:
        if await repo.user_by_telegram(db, from_id) is None:
            return NO_ACCOUNT
    await ctx.redis.set(ctx.keys.account_delete_asked(from_id), "1", ex=CONFIRM_SECONDS)
    return ASK_DELETE


def confirms_delete(job: Job) -> bool:
    """The phrase, typed by the user. A forwarded message never counts."""
    return not job.get("forwarded") and is_phrase(str(job.get("text") or ""))


async def confirm_delete(ctx: CommandContext, job: Job, chat_id: int) -> str:
    assert ctx.session_scope is not None
    assert ctx.chat is not None
    from_id = int(job.get("from_id") or chat_id)
    async with ctx.session_scope() as db:
        user = await repo.user_by_telegram(db, from_id)
    if user is None:  # also when the delete went through and only the answer got lost
        return NO_ACCOUNT
    key = ctx.keys.account_delete_asked(from_id)
    if not await ctx.redis.exists(key):
        return ASK_FIRST
    try:
        await delete_account(ctx.chat, ctx.session_scope, ctx.redis, ctx.keys, user.id)
    except TurnBusy:
        return BUSY
    await ctx.redis.delete(key)
    return DELETED
