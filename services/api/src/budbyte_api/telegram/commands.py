"""Bot commands the worker handles before normal chat: sign-in codes, /start, /ping."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from budbyte_api import repo
from budbyte_api.auth import codes
from budbyte_api.queue import Job
from budbyte_api.redis_keys import RedisKeys
from budbyte_api.settings import Settings
from budbyte_api.telegram.client import TelegramClient

log = structlog.get_logger()

# Opens a session inside a transaction (commit on success). None when no database is configured.
SessionScope = Callable[[], AbstractAsyncContextManager[AsyncSession]]
DbNow = Callable[[], Awaitable[datetime]]

LOGIN_PREFIX = "login_"

WELCOME = (
    "Hi, I'm BudByte, your memory buddy 👋\n"
    "Just talk to me like you would a friend: tell me things to remember, "
    "and I'll help you keep track of them."
)
SIGNED_IN = "Signed in on the web ✅ You can go back to the browser."
LINKED = "Linked ✅ This Telegram account is now connected to your BudByte account."
EXPIRED = "That sign-in link expired. Tap the button on the web again."
CONFLICT = (
    "This Telegram account already belongs to a different BudByte account, "
    "so I could not link it. Sign in with it directly, or ask for help."
)
DB_DOWN = "I can't reach my database right now. Please try again in a minute."


@dataclass(frozen=True)
class CommandContext:
    tg: TelegramClient
    redis: Any
    keys: RedisKeys
    settings: Settings
    session_scope: SessionScope | None = None
    db_now: DbNow | None = None


async def handle_command(ctx: CommandContext, job: Job) -> bool:
    """Handle a command message. True if it was one (the caller must not chat about it)."""
    text = str(job.get("text") or "").strip()
    if not text.startswith("/"):
        return False
    head, _, rest = text.partition(" ")
    command = head.split("@", 1)[0].lower()
    chat_id = int(job["chat_id"])
    if command == "/start":
        payload = rest.strip()
        if payload.startswith(LOGIN_PREFIX) and len(payload) > len(LOGIN_PREFIX):
            await _sign_in(ctx, job, chat_id, payload[len(LOGIN_PREFIX) :])
        else:
            await ctx.tg.send_message(chat_id, WELCOME)
        return True
    if command == "/ping":
        await ctx.tg.send_message(chat_id, await pong_text(ctx.db_now))
        return True
    return False


async def pong_text(db_now: DbNow | None) -> str:
    """Phase 1 smoke path: Telegram -> api -> Redis -> worker -> Postgres -> Telegram."""
    try:
        if db_now is None:
            raise RuntimeError("database not configured")
        return f"pong 🏓\nDB time: {(await db_now()).isoformat()}"
    except Exception as exc:
        log.warning("worker.db_unavailable", error=type(exc).__name__)
        return "pong 🏓\n(database unavailable)"


async def _sign_in(ctx: CommandContext, job: Job, chat_id: int, code: str) -> None:
    state = await codes.lookup(ctx.redis, ctx.keys, code)
    if state is None or state.get("status") != "pending":
        await ctx.tg.send_message(chat_id, EXPIRED)
        return
    if ctx.session_scope is None:
        await ctx.tg.send_message(chat_id, DB_DOWN)
        return
    # In a private chat the sender id equals the chat id; older queued jobs lack from_id.
    from_id = int(job.get("from_id") or chat_id)
    username = job.get("username")
    first_name = job.get("first_name")
    username = str(username) if username else None
    first_name = str(first_name) if first_name else None

    if state.get("mode") == "link":
        await _link(ctx, chat_id, code, state, from_id, username)
        return
    async with ctx.session_scope() as db:
        user = await repo.get_or_create_telegram_user(
            db,
            tg_id=from_id,
            username=username,
            first_name=first_name,
            is_admin=from_id == ctx.settings.admin_telegram_id,
        )
        user_id = str(user.id)
    if await codes.transition(ctx.redis, ctx.keys, code, status="done", user_id=user_id):
        await ctx.tg.send_message(chat_id, SIGNED_IN)
    else:
        await ctx.tg.send_message(chat_id, EXPIRED)


async def _link(
    ctx: CommandContext,
    chat_id: int,
    code: str,
    state: codes.CodeState,
    from_id: int,
    username: str | None,
) -> None:
    assert ctx.session_scope is not None
    target = state.get("link_user_id")
    if target is None:
        await ctx.tg.send_message(chat_id, EXPIRED)
        return
    try:
        async with ctx.session_scope() as db:
            await repo.link_identity(
                db,
                user_id=UUID(target),
                kind="telegram",
                subject=str(from_id),
                username=username,
            )
    except repo.IdentityConflict:
        await codes.transition(ctx.redis, ctx.keys, code, status="conflict")
        await ctx.tg.send_message(chat_id, CONFLICT)
        return
    if await codes.transition(ctx.redis, ctx.keys, code, status="done", user_id=target):
        await ctx.tg.send_message(chat_id, LINKED)
    else:
        await ctx.tg.send_message(chat_id, EXPIRED)
