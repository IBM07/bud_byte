"""Memory and profile commands and inline buttons for Telegram (spec 4.13).

Every action is scoped by the pressing user's id, resolved with a lookup that never creates
a user, so a forwarded button cannot touch anyone else's data. Text is never logged."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any
from uuid import UUID

import structlog

from budbyte_api import repo
from budbyte_api.chat.forget import forget_memories
from budbyte_api.chat.service import TurnBusy
from budbyte_api.memory.profile import ProposalNotFound, StaleProposal, VersionConflict
from budbyte_api.models import User
from budbyte_api.queue import Job
from budbyte_api.telegram.cards import where_card
from budbyte_api.telegram.text import TG_MESSAGE_LIMIT

if TYPE_CHECKING:  # commands imports this module, so a runtime import would be circular
    from budbyte_api.chat.service import ChatService
    from budbyte_api.memory.service import MemoryService
    from budbyte_api.telegram.commands import SessionScope

log = structlog.get_logger()

FORGET_PREFIX = "mem:f:"
KEEP = "mem:k"
APPLY_PREFIX = "prof:a:"
DISMISS_PREFIX = "prof:d:"
MEMORY_PREFIX = "mem:"
PROFILE_PREFIX = "prof:"

EMPTY_PROFILE = "Your profile is empty. Tell me about yourself and I'll suggest one."
FORGET_HELP = "Tell me what to forget, e.g. 'forget my old address'."
FORGOTTEN = "Forgotten ✅"
GONE = "That was already gone."
BUSY = "I'm still answering you. Tap again in a moment."
KEPT = "Okay, I'll keep it."
APPLIED = "Profile updated ✅"
DISMISSED = "Okay, I won't change your profile."
CONFLICT = "Your profile changed at the same time. Try again from /profile."
STALE = "Your profile changed since I suggested this, so I dropped the suggestion."
PROPOSAL_INTRO = "Here's an update I'd suggest for your profile:"

Buttons = list[list[tuple[str, str]]]


def forget_buttons(actions: list[tuple[str, str]]) -> Buttons:
    """One row per remembered item ((label, memory id)), then a way out."""
    rows = [[(f"Forget: {label}", f"{FORGET_PREFIX}{memory_id}")] for label, memory_id in actions]
    return [*rows, [("Keep everything", KEEP)]]


def proposal_buttons(revision_id: UUID) -> Buttons:
    return [
        [("Apply", f"{APPLY_PREFIX}{revision_id}"), ("Dismiss", f"{DISMISS_PREFIX}{revision_id}")]
    ]


async def _user(scope: SessionScope, tg_id: int) -> User | None:
    async with scope() as db:
        return await repo.user_by_telegram(db, tg_id)


def _uuid(raw: str) -> UUID | None:
    try:
        return UUID(raw)
    except ValueError:
        return None


async def where_text(scope: SessionScope, memory: MemoryService, tg_id: int) -> str:
    user = await _user(scope, tg_id)
    if user is None:
        return where_card(None, datetime.now(UTC), "UTC")
    now = datetime.now(UTC)
    return where_card(await memory.episodes.where_was_i(user.id, now), now, user.timezone)


async def profile_messages(
    scope: SessionScope, memory: MemoryService, tg_id: int
) -> tuple[str, str | None, UUID | None]:
    """(profile text, proposal text or None, proposal id or None)."""
    user = await _user(scope, tg_id)
    if user is None:
        return EMPTY_PROFILE, None, None
    view = await memory.profiles.get(user.id)
    proposal = view.proposal
    return (
        view.markdown or EMPTY_PROFILE,
        f"{PROPOSAL_INTRO}\n\n{proposal.after}\n\nWhy: {proposal.reason}" if proposal else None,
        proposal.id if proposal else None,
    )


@dataclass(frozen=True, slots=True)
class Press:
    """What a button press did. ``line`` is the status shown to the user."""

    line: str
    keep_reply: bool = False  # forget / keep extend the buddy's reply instead of replacing it
    drop: str | None = None  # callback_data of the one button to remove, or "*" for all
    retry: bool = False  # nothing happened: leave the message and its buttons as they are


def _forgotten(label: str) -> str:
    return f"Forgotten: {label} ✅" if label else FORGOTTEN


def _saved_rows(job: Job) -> list[list[list[str]]]:
    """The buttons the pressed message carried, as [[label, callback_data], ...] rows."""
    raw: Any = job.get("message_buttons")
    return raw if raw else []


def has_button(job: Job, data: object) -> bool:
    return any(callback == data for row in _saved_rows(job) for _, callback in row)


def _label_of(job: Job, data: str) -> str:
    for row in _saved_rows(job):
        for text, callback in row:
            if callback == data:
                return text.removeprefix("Forget: ")
    return ""


async def answer_press(
    scope: SessionScope, memory: MemoryService, chat: ChatService, job: Job
) -> Press | None:
    """What to do for a ``mem:`` / ``prof:`` press, or None when it is not ours."""
    data = str(job.get("data") or "")
    if data == KEEP:
        return Press(KEPT, keep_reply=True, drop="*")
    if not data.startswith((MEMORY_PREFIX, PROFILE_PREFIX)):
        return None
    target = _uuid(data.partition(":")[2].partition(":")[2])
    user = await _user(scope, int(job.get("from_id") or job["chat_id"]))
    if data.startswith(FORGET_PREFIX):
        if user is None or target is None:
            return Press(GONE, keep_reply=True, drop=data)
        try:
            count = await forget_memories(chat, memory, user.id, [target])
        except TurnBusy:
            return Press(BUSY, retry=True)
        if count:
            return Press(_forgotten(_label_of(job, data)), keep_reply=True, drop=data)
        return Press(GONE, keep_reply=True, drop=data)
    if user is None or target is None:
        return Press(GONE)
    if data.startswith(APPLY_PREFIX):
        try:
            await memory.profiles.apply(user.id, target)
        except StaleProposal:
            return Press(STALE)
        except VersionConflict:
            return Press(CONFLICT)
        except ProposalNotFound:
            return Press(GONE)
        return Press(APPLIED)
    if data.startswith(DISMISS_PREFIX):
        try:
            await memory.profiles.dismiss(user.id, target)
        except ProposalNotFound:
            return Press(GONE)
        return Press(DISMISSED)
    return Press(GONE)


@dataclass(frozen=True, slots=True)
class Edit:
    text: str
    buttons: Buttons | None
    followup: str | None = None  # a new message, when the edit cannot hold the status line


def compose_edit(job: Job, press: Press) -> Edit:
    """The message edit for a press. Replaces the text unless the press extends the reply and
    the original text came with the update; then only the buttons change."""
    original = job.get("message_text")
    if not press.keep_reply or original is None:
        return Edit(press.line, None)
    rows: Buttons = [[(t, d) for t, d in row] for row in _saved_rows(job)]
    if press.drop != "*":
        rows = [r for r in (_without(r, press.drop) for r in rows) if r]
        if not any(d.startswith(FORGET_PREFIX) for r in rows for _, d in r):
            rows = []  # "Keep everything" means nothing once no forget button is left
    else:
        rows = []
    extended = f"{original}\n\n{press.line}"
    if len(extended) <= TG_MESSAGE_LIMIT:
        return Edit(extended, rows or None)
    return Edit(str(original), rows or None, followup=press.line)


def _without(row: list[tuple[str, str]], data: str | None) -> list[tuple[str, str]]:
    return [(t, d) for t, d in row if d != data]
