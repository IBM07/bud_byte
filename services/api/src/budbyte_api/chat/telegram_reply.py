"""Telegram chat path: a non-command message becomes one agent turn and a (split) reply."""

from __future__ import annotations

import asyncio
import contextlib
import json

import structlog

from budbyte_api import repo
from budbyte_api.chat.service import ChatService, TurnBusy
from budbyte_api.graphs import TurnDelta
from budbyte_api.memory.types import Trust
from budbyte_api.queue import Job
from budbyte_api.telegram.client import TelegramError
from budbyte_api.telegram.commands import DB_DOWN, CommandContext

log = structlog.get_logger()

TG_MESSAGE_LIMIT = 4096
MAX_INPUT_CHARS = 4000
DONE_TTL_SECONDS = 24 * 3600

BUSY = "I'm still working on your last message. Please send that one again in a moment."
FAILED = "Sorry, something went wrong on my side. Please try again in a moment."
TEXT_ONLY = "I can only read text messages for now."
# Telegram shows "typing" for ~5 s per chat action, so refresh it while the turn runs.
TYPING_REFRESH_SECONDS = 4.0


def split_message(text: str, limit: int = TG_MESSAGE_LIMIT) -> list[str]:
    """Split on paragraph, then line, then word boundaries; hard-cut only as a last resort."""
    chunks: list[str] = []
    rest = text.strip()
    while len(rest) > limit:
        window = rest[:limit]
        cut = -1
        for sep in ("\n\n", "\n", " "):
            cut = window.rfind(sep)
            if cut > 0:
                break
        if cut <= 0:
            cut = limit
        chunks.append(rest[:cut].rstrip())
        rest = rest[cut:].lstrip()
    if rest:
        chunks.append(rest)
    return chunks or [""]


async def reply_to_message(ctx: CommandContext, chat: ChatService | None, job: Job) -> None:
    """Run the turn for a ``tg.message`` job and send the reply. Idempotent per update_id."""
    chat_id = int(job["chat_id"])
    update_id = job.get("update_id")
    done_key = reply_key = None
    if update_id is not None:
        done_key = ctx.keys.tg_turn_done(int(update_id))
        reply_key = ctx.keys.tg_turn_reply(int(update_id))
        if await ctx.redis.exists(done_key):
            log.info("worker.turn_already_done", update_id=update_id)
            return
        saved = await ctx.redis.get(reply_key)
        if saved is not None:  # the turn ran, delivery failed: finish delivering
            pending = json.loads(saved)
            await _deliver(ctx, chat_id, pending["parts"], pending["sent"], done_key, reply_key)
            return
    if chat is None or ctx.session_scope is None:
        await ctx.tg.send_message(chat_id, DB_DOWN)
        return
    text = str(job.get("text") or "").strip()
    if not text:
        await ctx.tg.send_message(chat_id, TEXT_ONLY)
        await _mark_done(ctx, done_key)
        return

    from_id = int(job.get("from_id") or chat_id)
    username = job.get("username")
    first_name = job.get("first_name")
    async with ctx.session_scope() as db:
        user = await repo.get_or_create_telegram_user(
            db,
            tg_id=from_id,
            username=str(username) if username else None,
            first_name=str(first_name) if first_name else None,
            is_admin=from_id == ctx.settings.admin_telegram_id,
        )
        user_id = str(user.id)
        timezone = user.timezone

    await _send_typing(ctx, chat_id)
    typing = asyncio.create_task(_keep_typing(ctx, chat_id))
    try:
        trust: Trust = "untrusted" if job.get("forwarded") else "trusted"
        reply = await _run(chat, user_id, text[:MAX_INPUT_CHARS], timezone, trust)
    except TurnBusy:
        reply = BUSY
    except Exception as exc:
        # Not retried: the turn may already be checkpointed, and a rerun would duplicate it.
        log.error("worker.turn_failed", error=type(exc).__name__)
        reply = FAILED
    finally:
        typing.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await typing
    await _deliver(ctx, chat_id, split_message(reply), 0, done_key, reply_key)


async def _deliver(
    ctx: CommandContext,
    chat_id: int,
    parts: list[str],
    sent: int,
    done_key: str | None,
    reply_key: str | None,
) -> None:
    """Send ``parts[sent:]``, recording progress so a retried job repeats nothing."""
    for index in range(sent, len(parts)):
        if reply_key is not None:
            progress = json.dumps({"parts": parts, "sent": index})
            await ctx.redis.set(reply_key, progress, ex=DONE_TTL_SECONDS)
        await ctx.tg.send_message(chat_id, parts[index])
    await _mark_done(ctx, done_key)
    if reply_key is not None:
        await ctx.redis.delete(reply_key)


async def _send_typing(ctx: CommandContext, chat_id: int) -> None:
    with contextlib.suppress(TelegramError, OSError):  # cosmetic: never block the reply
        await ctx.tg.send_chat_action(chat_id, "typing")


async def _keep_typing(ctx: CommandContext, chat_id: int) -> None:
    """Refresh "typing" while a long turn runs, until cancelled."""
    while True:
        await asyncio.sleep(TYPING_REFRESH_SECONDS)
        await _send_typing(ctx, chat_id)


async def _run(chat: ChatService, user_id: str, text: str, timezone: str, trust: Trust) -> str:
    streamed: list[str] = []
    final: str | None = None
    async for event in chat.turn(user_id, "telegram", text, timezone=timezone, trust=trust):
        if isinstance(event, TurnDelta):
            streamed.append(event.text)
        else:
            final = event.text
    return final if final is not None else "".join(streamed)


async def _mark_done(ctx: CommandContext, done_key: str | None) -> None:
    if done_key is not None:
        await ctx.redis.set(done_key, "1", ex=DONE_TTL_SECONDS)
