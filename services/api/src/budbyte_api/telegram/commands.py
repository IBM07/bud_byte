"""Bot commands the worker handles before normal chat: sign-in codes, /start, /ping."""

from __future__ import annotations

import contextlib
import json
from collections.abc import Awaitable, Callable
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any
from uuid import UUID

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from budbyte_api import repo
from budbyte_api.auth import codes
from budbyte_api.commitments.service import CommitmentService
from budbyte_api.queue import Job
from budbyte_api.redis_keys import RedisKeys
from budbyte_api.settings import Settings
from budbyte_api.telegram import (
    account_commands,
    desktop_buttons,
    memory_buttons,
    todo_buttons,
    todo_commands,
)
from budbyte_api.telegram.client import TelegramClient, TelegramError
from budbyte_api.telegram.text import split_message

if TYPE_CHECKING:
    from budbyte_api.chat.service import ChatService
    from budbyte_api.memory.service import MemoryService

log = structlog.get_logger()

# Opens a session inside a transaction (commit on success). None when no database is configured.
SessionScope = Callable[[], AbstractAsyncContextManager[AsyncSession]]
DbNow = Callable[[], Awaitable[datetime]]

LOGIN_PREFIX = "login_"
CALLBACK_PREFIX = "login:"
CANCEL = "no"
TODO_MESSAGE_TTL_SECONDS = 24 * 3600

CONFIRM_LOGIN = "Someone is signing in to BudByte on the web."
CONFIRM_LINK = (
    'Connect this Telegram account to the BudByte account "{name}"? '
    "Anyone signed in to that account will see your messages."
)
CONFIRM_HOW = (
    "Tap the number shown on the web page. Continue only if you started this yourself: "
    "if somebody sent you this link, tap Cancel."
)
DENIED = "Cancelled: I didn't sign anyone in. If it was you, start again from the web page."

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
    memory: MemoryService | None = None
    chat: ChatService | None = None


async def handle_command(ctx: CommandContext, job: Job) -> bool:
    """Handle a command message. True if it was one (the caller must not chat about it)."""
    text = str(job.get("text") or "").strip()
    if account_commands.confirms_delete(job):
        await _account_command(ctx, account_commands.confirm_delete, job)
        return True
    if not text.startswith("/"):
        return False
    head, _, rest = text.partition(" ")
    command = head.split("@", 1)[0].lower()
    chat_id = int(job["chat_id"])
    if command == "/start":
        payload = rest.strip()
        if payload.startswith(LOGIN_PREFIX) and len(payload) > len(LOGIN_PREFIX):
            await _ask_to_confirm(ctx, chat_id, payload[len(LOGIN_PREFIX) :])
        else:
            await ctx.tg.send_message(chat_id, WELCOME)
        return True
    if command == "/ping":
        await ctx.tg.send_message(chat_id, await pong_text(ctx.db_now))
        return True
    if command == "/forget":
        await ctx.tg.send_message(chat_id, memory_buttons.FORGET_HELP)
        return True
    if command in ("/where", "/profile"):
        await _memory_command(ctx, command, chat_id, int(job.get("from_id") or chat_id))
        return True
    if command == "/export":
        await _account_command(ctx, account_commands.send_export, job)
        return True
    if command == "/deleteaccount":
        await _account_command(ctx, account_commands.ask_delete, job)
        return True
    if command in ("/todos", "/nudges", "/timezone"):
        await _todo_command(ctx, command, " ".join(rest.split()), job, chat_id)
        return True
    if command in ("/pair", "/pc"):
        answer, buttons = await desktop_buttons.command(ctx, job, command, rest.strip())
        await ctx.tg.send_message(chat_id, answer, buttons=buttons)
        return True
    return False


async def _account_command(
    ctx: CommandContext,
    run: Callable[[CommandContext, Job, int], Awaitable[str | None]],
    job: Job,
) -> None:
    chat_id = int(job["chat_id"])
    if ctx.session_scope is None or ctx.chat is None:
        await ctx.tg.send_message(chat_id, DB_DOWN)
        return
    answer = await run(ctx, job, chat_id)
    if answer is not None:
        await ctx.tg.send_message(chat_id, answer)


async def _todo_command(
    ctx: CommandContext, command: str, query: str, job: Job, chat_id: int
) -> None:
    if ctx.session_scope is None:
        await ctx.tg.send_message(chat_id, DB_DOWN)
        return
    from_id, username, first_name = _sender(job, chat_id)
    async with ctx.session_scope() as db:  # /timezone may be the first thing somebody sends
        user = await repo.get_or_create_telegram_user(
            db,
            tg_id=from_id,
            username=username,
            first_name=first_name,
            is_admin=from_id == ctx.settings.admin_telegram_id,
        )
    now = datetime.now(UTC)
    if command == "/timezone":
        await ctx.tg.send_message(
            chat_id, await todo_commands.timezone_message(ctx, user, query, now)
        )
        return
    show = todo_commands.todos_message if command == "/todos" else todo_commands.nudges_message
    text, buttons = await show(ctx, user, now)
    if buttons:
        await ctx.tg.send_message(chat_id, text, buttons=buttons)
    else:
        await ctx.tg.send_message(chat_id, text)


async def _nudge_press(ctx: CommandContext, job: Job, chat_id: int, data: str) -> None:
    if ctx.session_scope is None:
        await ctx.tg.send_message(chat_id, DB_DOWN)
        return
    shown = await todo_commands.press_nudges(
        ctx, int(job.get("from_id") or chat_id), data, datetime.now(UTC)
    )
    if shown is None or shown[0] == job.get("message_text"):
        return  # Telegram refuses an edit that changes nothing
    text, buttons = shown
    try:
        await ctx.tg.edit_message_text(chat_id, int(job["message_id"]), text, buttons=buttons)
    except TelegramError:  # too old to edit: say it in a new message
        await ctx.tg.send_message(chat_id, text, buttons=buttons)


async def _memory_command(ctx: CommandContext, command: str, chat_id: int, tg_id: int) -> None:
    if ctx.memory is None or ctx.session_scope is None:
        await ctx.tg.send_message(chat_id, DB_DOWN)
        return
    if command == "/where":
        text = await memory_buttons.where_text(ctx.session_scope, ctx.memory, tg_id)
        await ctx.tg.send_message(chat_id, text)
        return
    profile, proposal, revision_id = await memory_buttons.profile_messages(
        ctx.session_scope, ctx.memory, tg_id
    )
    for part in split_message(profile):
        await ctx.tg.send_message(chat_id, part)
    if proposal is None or revision_id is None:
        return
    parts = split_message(proposal)
    for part in parts[:-1]:
        await ctx.tg.send_message(chat_id, part)
    await ctx.tg.send_message(
        chat_id, parts[-1], buttons=memory_buttons.proposal_buttons(revision_id)
    )


async def pong_text(db_now: DbNow | None) -> str:
    """Phase 1 smoke path: Telegram -> api -> Redis -> worker -> Postgres -> Telegram."""
    try:
        if db_now is None:
            raise RuntimeError("database not configured")
        return f"pong 🏓\nDB time: {(await db_now()).isoformat()}"
    except Exception as exc:
        log.warning("worker.db_unavailable", error=type(exc).__name__)
        return "pong 🏓\n(database unavailable)"


def _sender(job: Job, chat_id: int) -> tuple[int, str | None, str | None]:
    """(telegram id, username, first name). In a private chat the sender id equals the chat id;
    older queued jobs lack from_id."""
    username = job.get("username")
    first_name = job.get("first_name")
    return (
        int(job.get("from_id") or chat_id),
        str(username) if username else None,
        str(first_name) if first_name else None,
    )


async def _ask_to_confirm(ctx: CommandContext, chat_id: int, code: str) -> None:
    """Opening a sign-in link does nothing by itself: ask for the number on the web page."""
    state = await codes.lookup(ctx.redis, ctx.keys, code)
    if state is None or state.get("status") != "pending":
        await ctx.tg.send_message(chat_id, EXPIRED)
        return
    if ctx.session_scope is None:
        await ctx.tg.send_message(chat_id, DB_DOWN)
        return
    question = CONFIRM_LOGIN
    if state.get("mode") == "link":
        async with ctx.session_scope() as db:
            target = await repo.get_user(db, UUID(state.get("link_user_id", "")))
        if target is None:
            await ctx.tg.send_message(chat_id, EXPIRED)
            return
        question = CONFIRM_LINK.format(name=target.display_name)
    numbers = [(n, f"{CALLBACK_PREFIX}{code}:{n}") for n in state.get("options", [])]
    cancel = [("Cancel", f"{CALLBACK_PREFIX}{code}:{CANCEL}")]
    await ctx.tg.send_message(chat_id, f"{question}\n\n{CONFIRM_HOW}", buttons=[numbers, cancel])


async def handle_callback(ctx: CommandContext, job: Job) -> None:
    """A tapped confirmation button. One try: any answer but the right number ends the request."""
    chat_id = int(job["chat_id"])
    with contextlib.suppress(TelegramError, OSError):  # only stops the spinner
        await ctx.tg.answer_callback_query(str(job.get("callback_id") or ""))
    data = str(job.get("data") or "")
    if data.startswith((memory_buttons.MEMORY_PREFIX, memory_buttons.PROFILE_PREFIX)):
        await _memory_press(ctx, job, chat_id)
        return
    if data.startswith(desktop_buttons.PREFIX):
        await desktop_buttons.press(ctx, job, chat_id)
        return
    if data.startswith(todo_buttons.TODO_PREFIX):
        await _todo_press(ctx, job, chat_id)
        return
    if data.startswith(todo_commands.NUDGE_PREFIX):
        await _nudge_press(ctx, job, chat_id, data)
        return
    if not data.startswith(CALLBACK_PREFIX):
        return
    code, sep, choice = data.removeprefix(CALLBACK_PREFIX).rpartition(":")
    if not sep or not code:
        return

    async def close(text: str) -> None:
        try:
            await ctx.tg.edit_message_text(chat_id, int(job["message_id"]), text)
        except TelegramError:  # too old to edit: say it in a new message
            await ctx.tg.send_message(chat_id, text)

    state = await codes.lookup(ctx.redis, ctx.keys, code)
    if state is None:
        await close(EXPIRED)
        return
    if state.get("status") != "pending":
        return  # already answered; leave the earlier outcome on screen
    if choice != state.get("number"):
        if await codes.transition(ctx.redis, ctx.keys, code, status="denied"):
            await close(DENIED)
        return
    if ctx.session_scope is None:
        await ctx.tg.send_message(chat_id, DB_DOWN)
        return
    if state.get("mode") == "link":
        await close(await _link(ctx, job, chat_id, code, state))
    else:
        await close(await _sign_in(ctx, job, chat_id, code))


async def _memory_press(ctx: CommandContext, job: Job, chat_id: int) -> None:
    if ctx.memory is None or ctx.chat is None or ctx.session_scope is None:
        await ctx.tg.send_message(chat_id, DB_DOWN)
        return
    saved = await _last_edit(ctx, job, chat_id)
    if saved is not None and not memory_buttons.has_button(saved, job.get("data")):
        return  # tapped twice: done already, and the message says so
    press = await memory_buttons.answer_press(ctx.session_scope, ctx.memory, ctx.chat, job)
    if press is None:
        return
    if press.retry:
        await ctx.tg.send_message(chat_id, press.line)
        return
    job = {**job, **(saved or {})}
    edit = memory_buttons.compose_edit(job, press)
    known = job.get("message_text") is not None  # not for a message too old to come with its text
    if await _apply_edit(ctx, job, chat_id, edit, press.line) and known:
        await _keep_edit(ctx, job, chat_id, edit)


def commitment_service(ctx: CommandContext) -> CommitmentService | None:
    if ctx.session_scope is None:
        return None
    return CommitmentService(ctx.session_scope, ctx.redis, ctx.keys, lambda: datetime.now(UTC))


async def _todo_press(ctx: CommandContext, job: Job, chat_id: int) -> None:
    service = commitment_service(ctx)
    if service is None or ctx.session_scope is None:
        await ctx.tg.send_message(chat_id, DB_DOWN)
        return
    line = await todo_buttons.answer_press(ctx.session_scope, service, job)
    job = {**job, **(await _last_edit(ctx, job, chat_id) or {})}
    edit = todo_buttons.compose_edit(job, line)
    if await _apply_edit(ctx, job, chat_id, edit, line):
        await _keep_edit(ctx, job, chat_id, edit)


async def _last_edit(ctx: CommandContext, job: Job, chat_id: int) -> Job | None:
    """The message as the last press left it. A press carries it as it was when tapped, and after
    a quick second tap that is out of date."""
    saved = await ctx.redis.get(ctx.keys.todo_message(chat_id, int(job["message_id"])))
    return None if saved is None else json.loads(saved)


async def _keep_edit(
    ctx: CommandContext, job: Job, chat_id: int, edit: memory_buttons.Edit
) -> None:
    state = {"message_text": edit.text, "message_buttons": edit.buttons or []}
    key = ctx.keys.todo_message(chat_id, int(job["message_id"]))
    await ctx.redis.set(key, json.dumps(state), ex=TODO_MESSAGE_TTL_SECONDS)


async def _apply_edit(
    ctx: CommandContext, job: Job, chat_id: int, edit: memory_buttons.Edit, line: str
) -> bool:
    """True when the message itself was edited."""
    try:
        if edit.buttons:
            await ctx.tg.edit_message_text(
                chat_id, int(job["message_id"]), edit.text, buttons=edit.buttons
            )
        else:
            await ctx.tg.edit_message_text(chat_id, int(job["message_id"]), edit.text)
    except TelegramError:  # too old to edit: say it in a new message
        await ctx.tg.send_message(chat_id, line)
        return False
    if edit.followup:
        await ctx.tg.send_message(chat_id, edit.followup)
    return True


async def _sign_in(ctx: CommandContext, job: Job, chat_id: int, code: str) -> str:
    assert ctx.session_scope is not None
    from_id, username, first_name = _sender(job, chat_id)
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
        return SIGNED_IN
    return EXPIRED


async def _link(
    ctx: CommandContext, job: Job, chat_id: int, code: str, state: codes.CodeState
) -> str:
    assert ctx.session_scope is not None
    from_id, username, _ = _sender(job, chat_id)
    target = state.get("link_user_id")
    if target is None:
        return EXPIRED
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
        return CONFLICT
    if await codes.transition(ctx.redis, ctx.keys, code, status="done", user_id=target):
        return LINKED
    return EXPIRED
