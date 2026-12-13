"""Memory and profile commands and inline buttons for Telegram (spec 4.13).

Every action is scoped by the pressing user's id, resolved with a lookup that never creates
a user, so a forwarded button cannot touch anyone else's data. Text is never logged."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING
from uuid import UUID

import structlog

from budbyte_api import repo
from budbyte_api.memory.profile import ProposalNotFound, StaleProposal
from budbyte_api.models import User
from budbyte_api.queue import Job
from budbyte_api.telegram.cards import where_card

if TYPE_CHECKING:  # commands imports this module, so a runtime import would be circular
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
KEPT = "Okay, I'll keep it."
APPLIED = "Profile updated ✅"
DISMISSED = "Okay, I won't change your profile."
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


async def answer_press(scope: SessionScope, memory: MemoryService, job: Job) -> str | None:
    """The text to show after a ``mem:`` / ``prof:`` press, or None when it is not ours."""
    data = str(job.get("data") or "")
    if data == KEEP:
        return KEPT
    if not data.startswith((MEMORY_PREFIX, PROFILE_PREFIX)):
        return None
    target = _uuid(data.partition(":")[2].partition(":")[2])
    user = await _user(scope, int(job.get("from_id") or job["chat_id"]))
    if user is None or target is None:
        return GONE
    if data.startswith(FORGET_PREFIX):
        forgotten = await memory.forget(user.id, [target])
        return FORGOTTEN if forgotten else GONE
    if data.startswith(APPLY_PREFIX):
        try:
            await memory.profiles.apply(user.id, target)
        except StaleProposal:
            return STALE
        except ProposalNotFound:
            return GONE
        return APPLIED
    if data.startswith(DISMISS_PREFIX):
        try:
            await memory.profiles.dismiss(user.id, target)
        except ProposalNotFound:
            return GONE
        return DISMISSED
    return GONE
