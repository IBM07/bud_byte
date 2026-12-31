"""Telegram chat path: a non-command message becomes one agent turn and a (split) reply."""

from __future__ import annotations

import asyncio
import contextlib
import json
from typing import Any, cast
from uuid import NAMESPACE_URL, UUID, uuid5

import structlog

from budbyte_api import repo
from budbyte_api.chat.service import ChatService, TurnBusy
from budbyte_api.desktop import store
from budbyte_api.graphs import TurnDelta
from budbyte_api.graphs.state import TurnAction
from budbyte_api.memory.types import Trust
from budbyte_api.queue import MAX_ATTEMPTS, Job
from budbyte_api.telegram.client import TelegramError
from budbyte_api.telegram.commands import DB_DOWN, CommandContext
from budbyte_api.telegram.desktop_buttons import ask_buttons
from budbyte_api.telegram.memory_buttons import Buttons, forget_buttons
from budbyte_api.telegram.text import split_message
from budbyte_api.telegram.todo_buttons import added_buttons
from budbyte_api.telegram.todo_notes import remember_reply

log = structlog.get_logger()

MAX_INPUT_CHARS = 4000
DONE_TTL_SECONDS = 24 * 3600

BUSY = "I'm still working on your last message. Please send that one again in a moment."
FAILED = "Sorry, something went wrong on my side. Please try again in a moment."
TEXT_ONLY = "I can only read text messages for now."
# Telegram shows "typing" for ~5 s per chat action, so refresh it while the turn runs.
TYPING_REFRESH_SECONDS = 4.0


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
            saved_rows: list[list[list[str]]] = pending.get("buttons") or []
            resume: Buttons = [[(pair[0], pair[1]) for pair in row] for row in saved_rows]
            await _deliver(
                ctx,
                chat_id,
                pending["parts"],
                pending["sent"],
                done_key,
                reply_key,
                resume or None,
                pending.get("reply_id"),
                pending.get("pc_action"),
            )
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
        reply, actions, reply_id = await _run(
            chat, user_id, text[:MAX_INPUT_CHARS], timezone, trust, _message_id(update_id)
        )
    except TurnBusy:
        # A reply is being written, on the web perhaps. Back in line: others are not kept waiting.
        if int(job.get("_attempts", 0)) + 1 < MAX_ATTEMPTS:
            raise
        reply, actions, reply_id = BUSY, [], None
    except Exception as exc:
        # Not retried: the turn may already be checkpointed, and a rerun would duplicate it.
        log.error("worker.turn_failed", error=type(exc).__name__)
        reply, actions, reply_id = FAILED, [], None
    finally:
        typing.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await typing
    buttons = _buttons(actions)
    pc_action = next((a["action_id"] for a in actions if a["type"] == "desktop"), None)
    parts = split_message(reply)
    await _deliver(ctx, chat_id, parts, 0, done_key, reply_key, buttons, reply_id, pc_action)


def _buttons(actions: list[TurnAction]) -> Buttons | None:
    forget = [(a["label"], a["memory_id"]) for a in actions if a["type"] == "forget"]
    added = [(UUID(a["commitment_id"]), a["label"]) for a in actions if a["type"] == "todo"]
    rows = (forget_buttons(forget) if forget else []) + (added_buttons(added) if added else [])
    for a in actions:
        if a["type"] == "desktop" and a["always"] is not None:
            rows += ask_buttons(UUID(a["action_id"]), always=a["always"])
    return rows or None


async def _deliver(
    ctx: CommandContext,
    chat_id: int,
    parts: list[str],
    sent: int,
    done_key: str | None,
    reply_key: str | None,
    buttons: Buttons | None = None,
    reply_id: str | None = None,
    pc_action: str | None = None,
) -> None:
    """Send ``parts[sent:]``, recording progress so a retried job repeats nothing. Buttons go
    under the last part only."""
    for index in range(sent, len(parts)):
        if reply_key is not None:
            progress = json.dumps(
                {
                    "parts": parts,
                    "sent": index,
                    "buttons": buttons,
                    "reply_id": reply_id,
                    "pc_action": pc_action,
                }
            )
            await ctx.redis.set(reply_key, progress, ex=DONE_TTL_SECONDS)
        last = index == len(parts) - 1
        if buttons and last:
            message = await ctx.tg.send_message(chat_id, parts[index], buttons=buttons)
        else:
            message = await ctx.tg.send_message(chat_id, parts[index])
        if last and pc_action is not None:
            await _remember_question(ctx, pc_action, message)
        if last and reply_id is not None:
            await remember_reply(
                ctx.redis,
                ctx.keys,
                reply_id,
                chat_id=chat_id,
                sent=message,
                text=parts[index],
                buttons=buttons,
            )
    await _mark_done(ctx, done_key)
    if reply_key is not None:
        await ctx.redis.delete(reply_key)


async def _remember_question(ctx: CommandContext, action_id: str, message: Any) -> None:
    """So that what became of it replaces this message. Without it a new one is sent."""
    if ctx.session_scope is None or not isinstance(message, dict):
        return
    try:
        async with ctx.session_scope() as db:
            sent = cast(dict[str, Any], message)
            await store.set_message(db, UUID(action_id), int(sent["message_id"]))
    except Exception as exc:  # the question is out already: sending it again would be worse
        log.warning("desktop.message_not_kept", error=type(exc).__name__)


async def _send_typing(ctx: CommandContext, chat_id: int) -> None:
    with contextlib.suppress(TelegramError, OSError):  # cosmetic: never block the reply
        await ctx.tg.send_chat_action(chat_id, "typing")


async def _keep_typing(ctx: CommandContext, chat_id: int) -> None:
    """Refresh "typing" while a long turn runs, until cancelled."""
    while True:
        await asyncio.sleep(TYPING_REFRESH_SECONDS)
        await _send_typing(ctx, chat_id)


def _message_id(update_id: object) -> str | None:
    """The same for every run of a job, so a turn cut off by a shutdown is not recorded twice."""
    return None if update_id is None else uuid5(NAMESPACE_URL, f"tg:{update_id}").hex


async def _run(
    chat: ChatService, user_id: str, text: str, timezone: str, trust: Trust, message_id: str | None
) -> tuple[str, list[TurnAction], str | None]:
    streamed: list[str] = []
    final: str | None = None
    actions: list[TurnAction] = []
    reply_id: str | None = None
    async for event in chat.turn(
        user_id, "telegram", text, timezone=timezone, trust=trust, message_id=message_id
    ):
        if isinstance(event, TurnDelta):
            streamed.append(event.text)
        else:
            final = event.text
            actions = list(event.actions)
            reply_id = event.message_id
    return (final if final is not None else "".join(streamed)), actions, reply_id


async def _mark_done(ctx: CommandContext, done_key: str | None) -> None:
    if done_key is not None:
        await ctx.redis.set(done_key, "1", ex=DONE_TTL_SECONDS)
