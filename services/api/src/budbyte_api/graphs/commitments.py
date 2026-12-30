"""Commitments node: carries out a direct to-do request before the companion replies.

The companion only confirms what this node really did, from the lines it leaves in
``TodoContext``. Any failure degrades to "unavailable": chat must never break because of
to-dos. Never log titles or message text: counts only."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import date, datetime, timedelta
from typing import TYPE_CHECKING, Any
from uuid import UUID

import structlog
from langchain_core.runnables import RunnableConfig

from budbyte_api.commitments.due import Due, repeat_text, resolve, resolve_move
from budbyte_api.commitments.recurrence import local_start
from budbyte_api.commitments.types import (
    DuplicateCommitment,
    InvalidCommitment,
    NewCommitment,
    RepeatRule,
)
from budbyte_api.graphs.commitment_parser import MAX_ITEMS, ParsedItem, parse, parse_request
from budbyte_api.graphs.state import (
    AgentState,
    MemoryContext,
    TodoAction,
    TodoContext,
    Turn,
    readable,
)
from budbyte_api.llm.types import LLMGateway
from budbyte_api.memory.config import MAX_MARKDOWN
from budbyte_api.models import Commitment
from budbyte_api.nudges.policy import Defer, Send, decide
from budbyte_api.nudges.prefs import NudgePrefs
from budbyte_api.nudges.templates import when_text
from budbyte_api.timezones import zone_of

if TYPE_CHECKING:  # type-only: a runtime import closes the graphs <-> memory cycle
    from budbyte_api.commitments.service import CommitmentService
    from budbyte_api.memory.service import MemoryService

log = structlog.get_logger()

MIN_CONFIDENCE = 0.6
SHOWN_TODOS = 30
LISTED_TODOS = 8
QUOTE_CHARS = 300


def wants_commitments(state: AgentState) -> bool:
    route = state.get("route")
    return (
        state.get("failure") is None
        and route is not None
        and route.intent == "commitment"
        and route.confidence >= MIN_CONFIDENCE
    )


def describe(row: Commitment, now: datetime, tz: str) -> str:
    """ "Call Sam · tomorrow 3:00 pm · every weekday"."""
    parts = [row.title]
    if row.due_at is not None:
        parts.append(when_text(row.due_at, row.due_kind, now, tz))
    if row.recurrence:
        parts.append(repeat_text(RepeatRule.model_validate(row.recurrence)))
    return " · ".join(parts)


def todo_action(row: Commitment) -> TodoAction:
    return {
        "type": "todo",
        "commitment_id": str(row.id),
        "label": row.title,
        "due_at": row.due_at.isoformat() if row.due_at else None,
        "due_kind": row.due_kind,
    }


def _due_of(row: Commitment) -> Due:
    rule = RepeatRule.model_validate(row.recurrence) if row.recurrence else None
    return Due(row.due_at, row.due_kind, rule)  # type: ignore[arg-type]


MAX_HOLDS = 3
PAUSED_NOTE = " (nudges are paused, so it comes when you resume them, or"


async def load_prefs(todos: CommitmentService, user_id: UUID) -> NudgePrefs | None:
    """None when they can't be read: the to-do is saved, so just don't promise a time."""
    try:
        return await todos.nudge_prefs(user_id)
    except Exception as exc:
        log.warning("commitments.prefs_failed", error=type(exc).__name__)
        return None


def reminder_note(
    at: datetime | None, kind: str, prefs: NudgePrefs | None, now: datetime, tz: str
) -> tuple[str, bool]:
    """What will really happen at a clock time, and whether the reminder is held back. Asks the
    sender's own rule (`decide`), so the reply never promises 2 minutes when quiet hours or a
    pause will hold the nudge back."""
    if kind != "datetime" or at is None:
        return "", False
    if at <= now:
        return " (that time has already passed)", False
    if prefs is None:
        return "", False
    decision = decide(prefs, at, at, tz, 0)
    if isinstance(decision, Send):
        return " (reminder set)", False
    if not isinstance(decision, Defer):
        return f"{PAUSED_NOTE} in the next daily check-in)", True
    until = decision.until
    for _ in range(MAX_HOLDS):  # the sender decides again then: a pause can end in quiet hours
        later = decide(prefs, until, until, tz, 0)
        if not isinstance(later, Defer):
            break
        until = later.until
    comes = when_text(until, "datetime", now, tz)
    if decision.reason == "paused":
        return f"{PAUSED_NOTE} {comes})", True
    return f" (reminder set, but it comes {comes} because of quiet hours)", True


def added_context(
    rows: Sequence[Commitment],
    now: datetime,
    tz: str,
    *,
    zone_hint: bool,
    prefs: NudgePrefs | None = None,
) -> TodoContext:
    """To-dos picked up while saving something else ("remember to call Sam tomorrow")."""
    notes = [reminder_note(row.due_at, row.due_kind, prefs, now, tz) for row in rows]
    return TodoContext(
        zone_hint=zone_hint,
        mode="changed",
        held=any(held for _, held in notes),
        titles=[row.title for row in rows],
        lines=[
            f"Added: {describe(row, now, tz)}{note}"
            for row, (note, _) in zip(rows, notes, strict=True)
        ],
        actions=[todo_action(row) for row in rows],
    )


class _Run:
    """One message's changes, applied in order."""

    def __init__(
        self,
        todos: CommitmentService,
        rows: list[Commitment],
        user_id: UUID,
        turn: Turn,
        now: datetime,
        tz: str,
    ) -> None:
        self.todos, self.rows, self.user_id = todos, rows, user_id
        self.turn, self.now, self.tz = turn, now, tz
        self.lines: list[str] = []
        self.actions: list[TodoAction] = []
        self.timed = False
        self.listed = False
        self.held = False
        self.titles: list[str] = []
        self._prefs: NudgePrefs | None = None
        self._prefs_read = False

    async def _note(self, due: Due) -> str:
        if due.kind == "datetime" and not self._prefs_read:
            self._prefs, self._prefs_read = await load_prefs(self.todos, self.user_id), True
        note, held = reminder_note(due.at, due.kind, self._prefs, self.now, self.tz)
        self.held |= held
        return note

    async def apply(self, item: ParsedItem) -> None:
        if item.op == "create":
            await self._create(item)
        elif item.op == "list":
            await self._list(item)
        elif item.target is None:
            self.lines.append("Not changed: could not tell which to-do was meant")
        else:
            await self._change(item, self.rows[item.target - 1])

    async def _create(self, item: ParsedItem) -> None:
        due = resolve(item, self.now, self.tz)
        new = NewCommitment(
            title=item.title or "",
            source_channel=self.turn["channel"],
            origin="explicit",
            due_at=due.at,
            due_kind=due.kind,
            quote=self.turn["text"][:QUOTE_CHARS],
            source_message_id=self.turn["id"],
            recurrence=due.rule,
        )
        row, created = await self.todos.add(self.user_id, new, tz=self.tz)
        self.titles.append(row.title)
        text = describe(row, self.now, self.tz)
        if not created:
            self.lines.append(f"Already on the list: {text}")
            return
        self.lines.append(f"Added: {text}{await self._note(due)}")
        self.actions.append(todo_action(row))
        self.timed |= due.kind == "datetime"

    async def _change(self, item: ParsedItem, row: Commitment) -> None:
        self.titles.append(row.title)
        if item.op == "complete":
            done = await self.todos.complete(self.user_id, row.id, tz=self.tz)
            if done is None:
                self.lines.append(f"Not found any more: {row.title}")
                return
            line = f"Ticked off: {row.title}"
            if done[1] is not None and done[1].due_at is not None:
                following = when_text(done[1].due_at, done[1].due_kind, self.now, self.tz)
                line += f" (next one: {following})"
            self.lines.append(line)
            return
        if item.op == "cancel":
            await self.todos.remove(self.user_id, row.id)
            self.lines.append(f"Removed: {row.title}")
            return
        due = resolve_move(item, _due_of(row), self.now, self.tz)
        if due is None:
            self.lines.append(f"Not changed, no new time was given: {row.title}")
            return
        changes = due.changes()
        if due.rule is not None:
            changes["recurrence"] = due.rule
        try:
            moved = await self.todos.update(self.user_id, row.id, changes)
        except (DuplicateCommitment, InvalidCommitment):
            self.lines.append(f"Not changed, the same to-do is already there then: {row.title}")
            return
        if moved is None:
            self.lines.append(f"Not found any more: {row.title}")
            return
        self.lines.append(f"Moved: {describe(moved, self.now, self.tz)}{await self._note(due)}")
        self.timed |= due.kind == "datetime"

    async def _list(self, item: ParsedItem) -> None:
        self.listed = True
        rows = self.rows  # what ``target`` numbers point at: never replaced
        if self.lines:  # earlier items in this message may have changed the list
            rows = await self.todos.unfinished(self.user_id, limit=SHOWN_TODOS)
        if item.date is not None:
            # Everything up to the end of that day, so overdue to-dos are not hidden.
            end = local_start(date.fromisoformat(item.date) + timedelta(days=1), self.tz)
            rows = [r for r in rows if r.due_at is not None and r.due_at < end]
        self.lines += [describe(r, self.now, self.tz) for r in rows[:LISTED_TODOS]]
        if len(rows) > LISTED_TODOS:
            self.lines.append(f"and {len(rows) - LISTED_TODOS} more")
        if not rows:
            self.lines.append("(nothing on the list for that)")


def make_commitments_node(
    gateway: LLMGateway,
    todos: CommitmentService | None,
    memory: MemoryService | None,
    *,
    clock: Callable[[], datetime],
) -> Any:
    async def run(state: AgentState, config: RunnableConfig) -> dict[str, Any]:
        configurable = config.get("configurable") or {}
        turns = readable(state.get("messages", []), state.get("forgotten_at"))
        turn = next((t for t in reversed(turns) if t["role"] == "user"), None)
        raw_uid = configurable.get("user_id")
        if todos is None or turn is None or raw_uid is None:
            return {"todo": TodoContext(mode="unavailable", lines=[])}
        # Fail closed, as for memories: someone else's words never change the list.
        if configurable.get("trust") != "trusted":
            return {"todo": TodoContext(mode="untrusted", lines=[])}
        user_id = UUID(str(raw_uid))
        tz = str(configurable.get("timezone") or "UTC")
        try:
            todo = await _handle(gateway, todos, turns, turn, user_id, tz, clock())
        except Exception as exc:  # quota, providers or the database: say so, change nothing more
            log.warning("commitments.node_failed", error=type(exc).__name__)
            todo = TodoContext(mode="unavailable", lines=[])
        update: dict[str, Any] = {"todo": todo}
        if todo["mode"] != "none":  # the memory node is skipped: still bring the profile
            update["memory"] = await _profile_only(memory, user_id)
        return update

    return run


async def _handle(
    gateway: LLMGateway,
    todos: CommitmentService,
    turns: list[Turn],
    turn: Turn,
    user_id: UUID,
    tz: str,
    now: datetime,
) -> TodoContext:
    rows = await todos.unfinished(user_id, limit=SHOWN_TODOS)
    req = parse_request(
        turn["text"],
        [describe(r, now, tz) for r in rows],
        now=now.astimezone(zone_of(tz)),
        tz=tz,
        last_buddy=next((t["text"] for t in reversed(turns) if t["role"] == "buddy"), None),
        user_id=str(user_id),
    )
    parsed = await parse(gateway, req, shown=len(rows))
    if not parsed.items:
        return TodoContext(mode="none", lines=[])
    run = _Run(todos, rows, user_id, turn, now, tz)
    items, cut = parsed.items[:MAX_ITEMS], parsed.items[MAX_ITEMS:]
    for item in items:
        try:
            await run.apply(item)
        except Exception as exc:
            # Earlier items are saved already: report them instead of losing the whole answer.
            log.warning("commitments.item_failed", op=item.op, error=type(exc).__name__)
            run.lines.append(f"Not saved, something went wrong: {item.title or 'one to-do'}")
    if cut:
        names = ", ".join(item.title or "a change" for item in cut)
        run.lines.append(f"Not added, too many at once: {names}")
    log.info("commitments.applied", items=len(items), cut=len(cut), created=len(run.actions))
    only_listed = run.listed and all(i.op == "list" for i in parsed.items)
    todo = TodoContext(
        mode="list" if only_listed else "changed",
        lines=run.lines,
        actions=run.actions,
        other_facts=parsed.has_other_facts,
        held=run.held,
        titles=run.titles,
    )
    if run.timed and await todos.zone_unconfirmed(user_id):
        todo["zone_hint"] = True
    return todo


async def _profile_only(memory: MemoryService | None, user_id: UUID) -> MemoryContext | None:
    if memory is None:
        return None
    try:
        profile = (await memory.profiles.get(user_id)).markdown[:MAX_MARKDOWN]
    except Exception as exc:
        log.warning("memory.node_failed", error=type(exc).__name__)
        return None
    return MemoryContext(mode="ambient", profile=profile, recalled=[])
