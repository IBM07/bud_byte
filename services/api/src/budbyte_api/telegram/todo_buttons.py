"""The buttons under nudges and check-ins, and what a press does.

Every press is scoped to the pressing user, resolved with a lookup that never creates one, so
a forwarded button cannot touch anyone else's to-dos. Titles are never logged."""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from datetime import datetime, time, timedelta
from typing import TYPE_CHECKING, Any
from uuid import UUID

from budbyte_api import repo
from budbyte_api.commitments import store
from budbyte_api.commitments.recurrence import local_start
from budbyte_api.commitments.service import CommitmentService
from budbyte_api.commitments.types import DuplicateCommitment
from budbyte_api.models import Commitment
from budbyte_api.nudges import activity
from budbyte_api.nudges.templates import when_text
from budbyte_api.queue import Job
from budbyte_api.telegram.memory_buttons import Edit
from budbyte_api.telegram.text import TG_MESSAGE_LIMIT
from budbyte_api.timezones import zone_of

if TYPE_CHECKING:  # commands imports this module, so a runtime import would be circular
    from budbyte_api.telegram.commands import SessionScope

TODO_PREFIX = "todo:"
DONE, SNOOZE, TOMORROW, KEEP, DROP = "d", "s", "t", "k", "x"
UNDO, LATER, TONIGHT, MORNING, NO_TIME = "u", "h", "n", "m", "z"
TONIGHT_AT, MORNING_AT = time(20), time(9)
SNOOZE_FOR = timedelta(hours=1)
LABEL_CHARS = 40

GONE = "That to-do is already gone."
ALREADY_DONE = "Already done ✅"
CLASH = "You already have that one for then."

Buttons = list[list[tuple[str, str]]]


def _data(action: str, commitment_id: UUID) -> str:
    return f"{TODO_PREFIX}{action}:{commitment_id}"


def nudge_buttons(commitment_id: UUID) -> Buttons:
    return [
        [
            ("Done ✅", _data(DONE, commitment_id)),
            ("Snooze 1h", _data(SNOOZE, commitment_id)),
            ("Tomorrow", _data(TOMORROW, commitment_id)),
        ]
    ]


def added_buttons(added: Sequence[tuple[UUID, str]]) -> Buttons:
    """Under a message that added to-dos: undo each, and quick times when there is just one."""
    if len(added) != 1:
        return [[(f"Undo: {_label(title)}", _data(UNDO, cid))] for cid, title in added]
    cid = added[0][0]
    return [
        [("Undo", _data(UNDO, cid)), ("+1h", _data(LATER, cid)), ("Tonight", _data(TONIGHT, cid))],
        [("Tomorrow morning", _data(MORNING, cid)), ("No time", _data(NO_TIME, cid))],
    ]


def _label(title: str, limit: int = LABEL_CHARS) -> str:
    return title if len(title) <= limit else title[: limit - 1].rstrip() + "…"


def checkin_buttons(
    due: Sequence[Commitment], quiet: Commitment | None, *, now: datetime, tz: str
) -> Buttons:
    seen = Counter(_label(row.title).casefold() for row in due)

    def name(row: Commitment) -> str:
        """The title, with its time when another button would read the same."""
        at = row.snoozed_until if row.status == "snoozed" else row.due_at
        if at is None or seen[_label(row.title).casefold()] < 2:
            return _label(row.title)
        kind = "datetime" if row.status == "snoozed" else row.due_kind
        when = when_text(at, kind, now, tz)
        return f"{_label(row.title, LABEL_CHARS - len(when) - 3)} · {when}"

    rows: Buttons = [[(f"✅ {name(row)}", _data(DONE, row.id))] for row in due]
    if quiet is not None:
        rows.append(
            [
                ("Keep", _data(KEEP, quiet.id)),
                ("Done ✅", _data(DONE, quiet.id)),
                ("Drop", _data(DROP, quiet.id)),
            ]
        )
    return rows


def _parse(data: str) -> tuple[str, UUID] | None:
    action, _, raw = data.removeprefix(TODO_PREFIX).partition(":")
    try:
        return action, UUID(raw)
    except ValueError:
        return None


def _tomorrow(row: Commitment, now: datetime, tz: str) -> dict[str, Any]:
    """Tomorrow, at the same local time if it had one."""
    zone = zone_of(tz)
    day = now.astimezone(zone).date() + timedelta(days=1)
    if row.due_kind == "datetime" and row.due_at is not None:
        clock = row.due_at.astimezone(zone).time()
        return {"due_at": datetime.combine(day, clock, zone), "due_kind": "datetime"}
    return {"due_at": local_start(day, tz), "due_kind": "date"}


def _quick_time(action: str, row: Commitment, now: datetime, tz: str) -> dict[str, Any]:
    zone = zone_of(tz)
    if action == NO_TIME:
        return {"due_at": None, "due_kind": "none"}
    if action == LATER:
        base = row.due_at if row.due_kind == "datetime" and row.due_at else now
        return {"due_at": max(base, now) + timedelta(hours=1), "due_kind": "datetime"}
    if action == TOMORROW:
        return _tomorrow(row, now, tz)
    today = now.astimezone(zone).date()
    if action == MORNING:
        at = datetime.combine(today + timedelta(days=1), MORNING_AT, zone)
    else:
        at = datetime.combine(today, TONIGHT_AT, zone)
        if at <= now:  # already past it: the soonest useful "tonight"
            at = now + timedelta(hours=1)
    return {"due_at": at, "due_kind": "datetime"}


async def answer_press(scope: SessionScope, service: CommitmentService, job: Job) -> str:
    """Do what the pressed ``todo:`` button says. Returns the status line for the user."""
    parsed = _parse(str(job.get("data") or ""))
    async with scope() as db:
        user = await repo.user_by_telegram(db, int(job.get("from_id") or job["chat_id"]))
        row = await store.get(db, user.id, parsed[1]) if user and parsed else None
    if user is None or parsed is None or row is None:
        return GONE
    action, title, tz, now = parsed[0], row.title, user.timezone, service.now()
    if row.status == "done":
        return ALREADY_DONE
    if action == KEEP:
        return f"Keeping it: {title}"
    if action in (DROP, UNDO):
        await service.remove(user.id, row.id)
        return f"{'Dropped' if action == DROP else 'Undone'}: {title}"
    if action == DONE:
        done = await service.complete(user.id, row.id, tz=tz)
        if done is None:
            return GONE
        await _outcome(scope, user.id, row.id, "done")
        following = done[1]
        if following is None or following.due_at is None:
            return f"Done: {title} ✅"
        when = when_text(following.due_at, following.due_kind, now, tz)
        return f"Done: {title} ✅ Next: {when}"
    if action == SNOOZE:
        until = now + SNOOZE_FOR
        if await service.snooze(user.id, row.id, until) is None:
            return GONE
        await _outcome(scope, user.id, row.id, "snoozed")
        return f"Snoozed until {when_text(until, 'datetime', now, tz)}: {title}"
    if action in (TOMORROW, LATER, TONIGHT, MORNING, NO_TIME):
        changes = _quick_time(action, row, now, tz)
        try:
            moved = await service.update(user.id, row.id, changes, tz=tz)
        except DuplicateCommitment:
            return CLASH
        if moved is None:
            return GONE
        if moved.due_at is None:
            return f"No time set: {title}"
        await _outcome(scope, user.id, row.id, "snoozed")
        return f"Moved to {when_text(moved.due_at, moved.due_kind, now, tz)}: {title}"
    return GONE


async def _outcome(scope: SessionScope, user_id: UUID, ref_id: UUID, outcome: str) -> None:
    async with scope() as db:
        await activity.set_outcome(db, user_id, ref_id, outcome)


def compose_edit(job: Job, line: str) -> Edit:
    """Add the status line and take away the pressed to-do's buttons, keeping the others."""
    original = job.get("message_text")
    if original is None:
        return Edit(line, None)
    parsed = _parse(str(job.get("data") or ""))
    saved: list[list[list[str]]] = job.get("message_buttons") or []
    rows: Buttons = []
    for row in saved:
        kept = [(t, d) for t, d in row if parsed is None or not d.endswith(str(parsed[1]))]
        if kept:
            rows.append(kept)
    extended = f"{original}\n\n{line}"
    if len(extended) <= TG_MESSAGE_LIMIT:
        return Edit(extended, rows or None)
    return Edit(str(original), rows or None, followup=line)
