"""PCs on Telegram: pairing, pausing, and answering what BudByte asks before it acts.

Every press is scoped to the pressing user, found with a lookup that never creates one. Codes,
names and what was asked are never logged."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import TYPE_CHECKING
from uuid import UUID

import structlog

from budbyte_api import repo
from budbyte_api.auth.rate import RATE_WINDOW_SECONDS, allowed
from budbyte_api.desktop import pairing, presence, replies, store
from budbyte_api.desktop.policy import signing_key
from budbyte_api.desktop.service import DesktopService
from budbyte_api.models import User
from budbyte_api.queue import Job
from budbyte_api.telegram.client import TelegramError
from budbyte_protocol.signing import plain_code

if TYPE_CHECKING:  # commands imports this module, so a runtime import would be circular
    from budbyte_api.telegram.commands import CommandContext

log = structlog.get_logger()

PREFIX = "pc:"
APPROVE, ALWAYS, DENY = "a", "w", "d"
PAUSE, RESUME, ASK_AGAIN = "p", "r", "f"
NUMBER, CANCEL = "n", "no"
LABEL_CHARS = 30

Buttons = list[list[tuple[str, str]]]
Shown = tuple[str, Buttons | None]


def utc_now() -> datetime:
    return datetime.now(UTC)


def desktop_service(ctx: CommandContext) -> DesktopService | None:
    """None where PC control is not set up."""
    if ctx.session_scope is None or signing_key(ctx.settings) is None:
        return None
    access = ctx.settings.desktop_access
    return DesktopService(ctx.session_scope, ctx.redis, ctx.keys, access, utc_now)


def _data(what: str, target: UUID) -> str:
    return f"{PREFIX}{what}:{target}"


def ask_buttons(action_id: UUID, *, always: bool) -> Buttons:
    rows: Buttons = [[("Approve", _data(APPROVE, action_id)), ("Deny", _data(DENY, action_id))]]
    if always:
        rows.append([("Always allow this", _data(ALWAYS, action_id))])
    return rows


def number_buttons(code: str, options: Sequence[str]) -> Buttons:
    head = f"{PREFIX}{NUMBER}:{plain_code(code)}"
    return [[(n, f"{head}:{n}") for n in options], [("Cancel", f"{head}:{CANCEL}")]]


async def command(ctx: CommandContext, job: Job, name: str, rest: str) -> Shown:
    """``/pair`` and ``/pc``: what to answer."""
    desk = desktop_service(ctx)
    if desk is None or ctx.session_scope is None:
        return replies.switched_off(), None
    from_id = int(job.get("from_id") or job["chat_id"])
    username, first_name = job.get("username"), job.get("first_name")
    async with ctx.session_scope() as db:  # may be the first thing somebody sends
        user = await repo.get_or_create_telegram_user(
            db,
            tg_id=from_id,
            username=str(username) if username else None,
            first_name=str(first_name) if first_name else None,
            is_admin=from_id == ctx.settings.admin_telegram_id,
        )
    if not desk.may_use(user):
        return replies.not_available(), None
    if name == "/pc":
        return await _pcs(ctx, desk, user)
    if job.get("forwarded"):
        return replies.pair_forwarded(), None
    if not rest:
        return replies.how_to_pair(), None
    limit, window = pairing.CLAIM_LIMIT, RATE_WINDOW_SECONDS
    if not await allowed(ctx.redis, ctx.keys, "pair_claim", str(user.id), limit, window=window):
        return replies.too_many_codes(), None
    claim = await pairing.claim(ctx.redis, ctx.keys, rest, user.id)
    if claim is None:
        return replies.bad_code(), None
    return replies.confirm_pair(claim.name), number_buttons(rest, claim.options)


async def _pcs(ctx: CommandContext, desk: DesktopService, user: User) -> Shown:
    async with desk.scope() as db:
        devices = await store.devices(db, user.id)
        grants = await store.always_allowed(db, user.id)
    if not devices:
        return replies.no_pc("telegram"), None
    reachable = await presence.online(ctx.redis, ctx.keys, [d.id for d in devices])
    lines: list[str] = []
    rows: Buttons = []
    for d in devices:
        lines.append(replies.pc_line(d, online=d.id in reachable))
        name = d.name if len(d.name) <= LABEL_CHARS else d.name[: LABEL_CHARS - 1] + "…"
        change = ("Resume", RESUME) if d.paused else ("Pause", PAUSE)
        rows.append([(f"{change[0]} {name}", _data(change[1], d.id))])
        mine = [g for g in grants if g.device_id == d.id]
        if mine:
            lines.append(replies.always_allowed(mine))
            rows.append([(f"Ask every time on {name}", _data(ASK_AGAIN, d.id))])
    return "\n".join([*lines, "", replies.pc_help()]), rows


async def press(ctx: CommandContext, job: Job, chat_id: int) -> None:
    what, _, rest = str(job.get("data") or "").removeprefix(PREFIX).partition(":")
    desk = desktop_service(ctx)
    if desk is None or ctx.session_scope is None:
        return
    async with ctx.session_scope() as db:
        user = await repo.user_by_telegram(db, int(job.get("from_id") or chat_id))
    if user is None or not desk.may_use(user):
        return
    shown: Shown | None = None
    if what == NUMBER:
        shown = await _number(desk, user, rest)
    else:
        try:
            target = UUID(rest)
        except ValueError:
            return
        if what in (APPROVE, ALWAYS, DENY):
            shown = await _decide(ctx, desk, user, chat_id, what, target)
        elif what in (PAUSE, RESUME, ASK_AGAIN):
            if what == ASK_AGAIN:
                await desk.ask_again(user.id, target)
            else:
                await desk.set_paused(user.id, target, what == PAUSE)
            shown = await _pcs(ctx, desk, user)
    if shown is None or shown[0] == job.get("message_text"):
        return  # Telegram refuses an edit that changes nothing
    try:
        await ctx.tg.edit_message_text(chat_id, int(job["message_id"]), shown[0], buttons=shown[1])
    except TelegramError:  # too old to edit: say it in a new message
        await ctx.tg.send_message(chat_id, shown[0], buttons=shown[1])


async def _number(desk: DesktopService, user: User, rest: str) -> Shown | None:
    code, _, number = rest.rpartition(":")
    if not code:
        return None
    device = await desk.pair(user, code, number)
    if device is not None:
        return replies.paired(device.name), None
    if await desk.paired_already(user, code):
        return None  # tapped twice: the message already says it is connected
    return (replies.pair_cancelled() if number == CANCEL else replies.wrong_number()), None


async def _decide(
    ctx: CommandContext,
    desk: DesktopService,
    user: User,
    chat_id: int,
    what: str,
    action_id: UUID,
) -> Shown | None:
    always = what == ALWAYS
    got = await desk.decide(user.id, action_id, approve=what != DENY, always=always, via="telegram")
    if got.status in ("already", "gone"):
        return None  # tapped twice, or not theirs. The message may show the result by now.
    if got.status in ("offline", "paused"):  # the question stays, for another try
        await ctx.tg.send_message(chat_id, got.text)
        return None
    if got.status == "approved" and always:
        return f"{got.text}\n{replies.always()}", None
    return got.text, None
