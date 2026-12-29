"""Reading and writing commitments. Functions take a session and never commit: the caller owns
the transaction, and syncs the due index (``nudges.index``) after it commits. Every query
filters ``user_id``; titles and quotes are never logged."""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import and_, case, delete, func, or_, select, text, tuple_
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from budbyte_api.commitments.recurrence import local_start, next_occurrence
from budbyte_api.commitments.types import (
    MAX_TEXT,
    MAX_TITLE,
    DueKind,
    DuplicateCommitment,
    InvalidCommitment,
    NewCommitment,
    NudgeEntry,
    RepeatRule,
)
from budbyte_api.models import Commitment
from budbyte_api.timezones import zone_of

# Half a day short of a week: check-ins jitter, and the seventh one must still count.
QUIET_AFTER = timedelta(days=6, hours=12)
PAST_GRACE = timedelta(hours=2)  # a due time just missed still gets its nudge


def clean_title(title: str) -> str:
    clean = " ".join(title.split())[:MAX_TITLE].rstrip()
    if not clean:
        raise InvalidCommitment("a to-do needs a title")
    return clean


def dedupe_key(title: str, due_at: datetime | None) -> str:
    """Same words and same due moment: the same commitment. Makes ingest safe to rerun."""
    due = str(int(due_at.timestamp())) if due_at else "none"
    return hashlib.sha256(f"{clean_title(title).casefold()}|{due}".encode()).hexdigest()


def nudge_time(row: Commitment) -> datetime | None:
    """When this commitment should be nudged. Date-only ones wait for the check-in."""
    if row.status == "done":
        return None
    if row.status == "snoozed":
        return row.snoozed_until
    return row.due_at if row.due_kind == "datetime" else None


def _upcoming(row: Commitment, now: datetime, grace: timedelta = PAST_GRACE) -> datetime | None:
    """``nudge_time``, unless it has long passed: then the check-in mentions it."""
    at = nudge_time(row)
    return at if at is not None and at > now - grace else None


def entry(row: Commitment) -> NudgeEntry:
    return NudgeEntry(row.id, row.next_nudge_at)


def _short(value: str | None) -> str | None:
    clean = " ".join(value.split())[:MAX_TEXT].rstrip() if value else ""
    return clean or None


def _check_due(due_at: datetime | None, due_kind: DueKind | str) -> None:
    if (due_kind == "none") != (due_at is None):
        raise InvalidCommitment("due_at and due_kind disagree")
    if due_at is not None and due_at.tzinfo is None:
        raise InvalidCommitment("due_at needs a time zone")


def _check_repeat(rule: RepeatRule | None, due_kind: DueKind | str) -> None:
    if rule is not None and due_kind != ("datetime" if rule.time else "date"):
        raise InvalidCommitment("a repeating to-do needs a due date that matches its rule")


async def _insert(db: AsyncSession, values: dict[str, Any]) -> UUID | None:
    result = await db.execute(
        pg_insert(Commitment)
        .values(**values)
        .on_conflict_do_nothing(
            index_elements=[Commitment.user_id, Commitment.dedupe_key],
            # Literal SQL: a bound value stops a cached plan from matching the partial index.
            index_where=text("status <> 'done'"),
        )
        .returning(Commitment.id)
    )
    return result.scalar_one_or_none()


async def create(
    db: AsyncSession, user_id: UUID, new: NewCommitment, *, now: datetime
) -> tuple[Commitment, bool]:
    """The commitment and whether it is new. An unfinished identical one is returned as is."""
    title = clean_title(new.title)
    _check_due(new.due_at, new.due_kind)
    _check_repeat(new.recurrence, new.due_kind)
    key = dedupe_key(title, new.due_at)
    values: dict[str, Any] = {
        "id": uuid4(),
        "user_id": user_id,
        "title": title,
        "context": _short(new.context),
        "quote": _short(new.quote),
        "source_channel": new.source_channel,
        "origin": new.origin,
        "source_message_id": new.source_message_id,
        "due_at": new.due_at,
        "due_kind": new.due_kind,
        "status": "open",
        "recurrence": new.recurrence.model_dump(exclude_none=True) if new.recurrence else None,
        "next_nudge_at": new.due_at
        if new.due_kind == "datetime" and new.due_at and new.due_at > now - PAST_GRACE
        else None,
        "dedupe_key": key,
        "created_at": now,
        "updated_at": now,
    }
    # Twice: the row that won the conflict may be finished or deleted before we read it.
    for _ in range(2):
        inserted = await _insert(db, values)
        if inserted is not None:
            row = await get(db, user_id, inserted)
            assert row is not None
            return row, True
        existing = await db.scalar(
            select(Commitment).where(
                Commitment.user_id == user_id,
                Commitment.dedupe_key == key,
                Commitment.status != "done",
            )
        )
        if existing is not None:
            return existing, False
    raise DuplicateCommitment


async def get(
    db: AsyncSession, user_id: UUID, commitment_id: UUID, *, lock: bool = False
) -> Commitment | None:
    stmt = (
        select(Commitment)
        .where(Commitment.user_id == user_id, Commitment.id == commitment_id)
        .execution_options(populate_existing=True)
    )
    return await db.scalar(stmt.with_for_update() if lock else stmt)


async def list_unfinished(db: AsyncSession, user_id: UUID, *, limit: int) -> list[Commitment]:
    """Open and snoozed, soonest due first, undated last."""
    rows = await db.scalars(
        select(Commitment)
        .where(Commitment.user_id == user_id, Commitment.status != "done")
        .order_by(Commitment.due_at.asc().nulls_last(), Commitment.created_at, Commitment.id)
        .limit(limit)
    )
    return list(rows)


async def page(
    db: AsyncSession,
    user_id: UUID,
    *,
    done: bool,
    limit: int,
    after: tuple[datetime, UUID] | None,
) -> tuple[list[Commitment], tuple[datetime, UUID] | None]:
    """Unfinished ones newest first, or finished ones latest first; and where to go on."""
    column = Commitment.completed_at if done else Commitment.created_at
    stmt = select(Commitment).where(
        Commitment.user_id == user_id,
        Commitment.status == "done" if done else Commitment.status != "done",
    )
    if after is not None:
        stmt = stmt.where(tuple_(column, Commitment.id) < after)
    rows = list(
        await db.scalars(stmt.order_by(column.desc(), Commitment.id.desc()).limit(limit + 1))
    )
    if len(rows) <= limit:
        return rows, None
    last = rows[limit - 1]
    at = last.completed_at if done else last.created_at
    assert at is not None
    return rows[:limit], (at, last.id)


async def from_messages(
    db: AsyncSession, user_id: UUID, message_ids: Sequence[str]
) -> list[Commitment]:
    """Unfinished to-dos these messages added, oldest first."""
    if not message_ids:
        return []
    rows = await db.scalars(
        select(Commitment)
        .where(
            Commitment.user_id == user_id,
            Commitment.source_message_id.in_(message_ids),
            Commitment.status != "done",
        )
        .order_by(Commitment.created_at, Commitment.id)
    )
    return list(rows)


async def list_due(
    db: AsyncSession, user_id: UUID, *, today: datetime, before: datetime, limit: int
) -> list[Commitment]:
    """Open commitments due from ``today`` until ``before``, with those whose snooze ended
    without a nudge (see ``fold``), then overdue ones, newest first: a pile of old to-dos must
    not crowd out what matters now."""
    current = or_(Commitment.due_at >= today, Commitment.snoozed_until.is_not(None))
    rows = await db.scalars(
        select(Commitment)
        .where(
            Commitment.user_id == user_id,
            Commitment.status == "open",
            or_(Commitment.due_at < before, Commitment.snoozed_until.is_not(None)),
        )
        .order_by(
            case((current, 0), else_=1),
            case((current, Commitment.due_at)).asc().nulls_last(),
            Commitment.due_at.desc(),
            Commitment.id,
        )
        .limit(limit)
    )
    return list(rows)


async def quiet_undated(db: AsyncSession, user_id: UUID, *, now: datetime) -> Commitment | None:
    """The undated commitment that has gone longest without a mention, if over a week."""
    cutoff = now - QUIET_AFTER
    return await db.scalar(
        select(Commitment)
        .where(
            Commitment.user_id == user_id,
            Commitment.status == "open",
            Commitment.due_at.is_(None),
            Commitment.updated_at < cutoff,
            or_(Commitment.last_nudged_at.is_(None), Commitment.last_nudged_at < cutoff),
        )
        .order_by(Commitment.last_nudged_at.asc().nulls_first(), Commitment.created_at)
        .limit(1)
    )


async def _save(db: AsyncSession, row: Commitment, now: datetime) -> Commitment:
    """Write the row. On ``DuplicateCommitment`` the caller must roll the transaction back."""
    row.updated_at = now
    try:
        await db.flush()
    except IntegrityError as exc:
        raise DuplicateCommitment from exc
    return row


async def update(
    db: AsyncSession,
    user_id: UUID,
    commitment_id: UUID,
    changes: dict[str, Any],
    *,
    now: datetime,
    tz: str | None = None,
) -> Commitment | None:
    """Apply ``title``, ``context``, ``recurrence`` and/or ``due_at`` with ``due_kind``.
    A new due date ends a snooze. With ``tz``, a repeat follows its to-do when that gains or
    loses a time of day. None when it is not this user's."""
    row = await get(db, user_id, commitment_id, lock=True)
    if row is None:
        return None
    title = clean_title(changes["title"]) if "title" in changes else row.title
    due_at, due_kind = row.due_at, row.due_kind
    if "due_at" in changes:
        due_at, due_kind = changes["due_at"], changes["due_kind"]
    rule = RepeatRule.model_validate(row.recurrence) if row.recurrence else None
    if "recurrence" in changes:
        rule = changes["recurrence"]
    elif due_at is None:
        rule = None  # nothing left to repeat from
    elif rule and tz and due_kind != row.due_kind:
        clock = due_at.astimezone(zone_of(tz)).strftime("%H:%M")
        rule = rule.model_copy(update={"time": clock if due_kind == "datetime" else None})
    _check_due(due_at, due_kind)
    if "recurrence" in changes or (rule and due_kind != row.due_kind):
        _check_repeat(rule, due_kind)
    # Validated before the row is touched, so a rejected change leaves it clean.
    row.title, row.due_at, row.due_kind = title, due_at, due_kind
    row.recurrence = rule.model_dump(exclude_none=True) if rule else None
    if "context" in changes:
        row.context = _short(changes["context"])
    if "due_at" in changes and row.status != "done":
        row.status, row.snoozed_until = "open", None
        # Only a new time re-arms the nudge: renaming an already nudged to-do must not.
        row.next_nudge_at = _upcoming(row, now)
    row.dedupe_key = dedupe_key(title, due_at)
    return await _save(db, row, now)


async def snooze(
    db: AsyncSession, user_id: UUID, commitment_id: UUID, until: datetime, *, now: datetime
) -> Commitment | None:
    """Hide it until ``until``, then nudge. None when missing or already done."""
    row = await get(db, user_id, commitment_id, lock=True)
    if row is None or row.status == "done":
        return None
    row.status, row.snoozed_until, row.next_nudge_at = "snoozed", until, until
    return await _save(db, row, now)


async def complete(
    db: AsyncSession, user_id: UUID, commitment_id: UUID, *, now: datetime, tz: str
) -> tuple[Commitment, Commitment | None] | None:
    """Mark it done. A repeating one also creates its next occurrence, returned second.
    Completing twice changes nothing; the row lock makes that hold for two taps at once."""
    row = await get(db, user_id, commitment_id, lock=True)
    if row is None:
        return None
    if row.status == "done":
        return row, None
    row.status, row.completed_at = "done", now
    row.snoozed_until = row.next_nudge_at = None
    await _save(db, row, now)  # first: the next occurrence may need this one's dedupe slot
    if not row.recurrence:
        return row, None
    rule = RepeatRule.model_validate(row.recurrence)
    following, created = await create(
        db,
        user_id,
        NewCommitment(
            title=row.title,
            context=row.context,
            quote=row.quote,
            source_channel=row.source_channel,
            origin=row.origin,  # type: ignore[arg-type]
            source_message_id=row.source_message_id,
            due_at=next_occurrence(rule, max(now, row.due_at or now), tz),
            due_kind="datetime" if rule.time else "date",
            recurrence=rule,
        ),
        now=now,
    )
    if created:
        row.next_id = following.id
        await db.flush()
    return row, following


async def reopen(
    db: AsyncSession, user_id: UUID, commitment_id: UUID, *, now: datetime
) -> tuple[Commitment, UUID | None] | None:
    """Undo ``complete``. The next occurrence it created goes away if it is still unfinished;
    its id comes second so the caller can drop it from the due index."""
    row = await get(db, user_id, commitment_id, lock=True)
    if row is None:
        return None
    if row.status != "done":
        return row, None
    removed: UUID | None = None
    if row.next_id is not None:
        removed = await db.scalar(
            delete(Commitment)
            .where(
                Commitment.user_id == user_id,
                Commitment.id == row.next_id,
                Commitment.status != "done",
            )
            .returning(Commitment.id)
        )
        row.next_id = None
    row.status, row.completed_at = "open", None
    row.next_nudge_at = _upcoming(row, now, timedelta())
    return await _save(db, row, now), removed


async def remove(db: AsyncSession, user_id: UUID, commitment_id: UUID) -> bool:
    """Hard delete (Undo, Drop). True if it existed."""
    gone = await db.scalar(
        delete(Commitment)
        .where(Commitment.user_id == user_id, Commitment.id == commitment_id)
        .returning(Commitment.id)
    )
    return gone is not None


async def mark_nudged(
    db: AsyncSession, user_id: UUID, ids: Sequence[UUID], *, now: datetime
) -> None:
    """Record that the user was told about these. A snooze that ran out ends here."""
    rows = await db.scalars(
        select(Commitment)
        .where(Commitment.user_id == user_id, Commitment.id.in_(ids), Commitment.status != "done")
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    for row in rows:
        row.last_nudged_at = now
        row.nudge_count += 1
        if row.next_nudge_at is not None and row.next_nudge_at <= now:
            row.next_nudge_at = None
        if row.snoozed_until is not None and row.snoozed_until <= now:
            row.status, row.snoozed_until = "open", None
    await db.flush()


async def defer_nudge(
    db: AsyncSession, user_id: UUID, commitment_id: UUID, until: datetime
) -> None:
    """Try the nudge again later. The due time the user sees does not change."""
    row = await get(db, user_id, commitment_id, lock=True)
    if row is not None and row.status != "done":
        row.next_nudge_at = until
        await db.flush()


async def release_held(
    db: AsyncSession, user_id: UUID, *, now: datetime, missed_since: datetime | None = None
) -> list[NudgeEntry]:
    """Nudges waiting past their own time (quiet hours, a pause, the daily limit): due at once,
    so sending decides again with the new settings. One that is simply not due yet stays.

    ``missed_since``: also those left to the next check-in (``fold``) that fell due since then
    and that the user was never told about."""
    own_time = func.coalesce(Commitment.snoozed_until, Commitment.due_at)
    waiting = Commitment.next_nudge_at > now
    if missed_since is not None:
        folded = and_(
            Commitment.next_nudge_at.is_(None),
            or_(Commitment.snoozed_until.is_not(None), Commitment.due_kind == "datetime"),
            own_time >= missed_since,
            own_time > Commitment.created_at,  # not one that was already past when added
            or_(Commitment.last_nudged_at.is_(None), Commitment.last_nudged_at < own_time),
        )
        waiting = or_(waiting, folded)
    rows = await db.scalars(
        select(Commitment)
        .where(
            Commitment.user_id == user_id,
            Commitment.status != "done",
            waiting,
            own_time <= now,
        )
        .with_for_update()
    )
    entries: list[NudgeEntry] = []
    for row in rows:
        row.next_nudge_at = now
        entries.append(NudgeEntry(row.id, now))
    await db.flush()
    return entries


async def fold(db: AsyncSession, user_id: UUID, commitment_id: UUID) -> None:
    """Drop the nudge and leave it to the next check-in. A finished snooze reopens but keeps
    ``snoozed_until``, which is how ``list_due`` finds it even without a due date."""
    row = await get(db, user_id, commitment_id, lock=True)
    if row is not None and row.status != "done":
        row.status, row.next_nudge_at = "open", None
        await db.flush()


def rebased(due_at: datetime, old_tz: str, new_tz: str) -> datetime:
    """The same calendar date's midnight in another zone."""
    return local_start(due_at.astimezone(zone_of(old_tz)).date(), new_tz)


async def rebase_dates(
    db: AsyncSession, user_id: UUID, *, old_tz: str, new_tz: str, now: datetime
) -> None:
    """After a time-zone change, keep date-only to-dos on the same calendar date. Timed ones
    are moments and stay put."""
    rows = await db.scalars(
        select(Commitment)
        .where(
            Commitment.user_id == user_id,
            Commitment.status != "done",
            Commitment.due_kind == "date",
        )
        .with_for_update()
    )
    for row in rows.all():
        assert row.due_at is not None
        row.due_at = rebased(row.due_at, old_tz, new_tz)
        row.dedupe_key = dedupe_key(row.title, row.due_at)
        row.updated_at = now
    await db.flush()
