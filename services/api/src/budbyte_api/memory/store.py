"""Writing and listing memories (spec 4.3). Functions take a session and never commit: the
caller owns the transaction. Every query filters ``user_id``; content is never logged."""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import re
from datetime import datetime
from typing import Any, Literal, cast
from uuid import UUID

from sqlalchemy import Boolean, Select, case, func, literal, literal_column, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import defer

from budbyte_api.db_types import to_literal
from budbyte_api.memory.config import DEDUPE_COS
from budbyte_api.memory.strength import strength
from budbyte_api.memory.types import (
    DuplicateMemory,
    MemoryView,
    NewMemory,
    StoreOutcome,
    Trust,
)
from budbyte_api.models import Memory

MAX_CONTENT = 500
REINFORCE_BUMP = 0.1


def normalise(content: str) -> tuple[str, str]:
    """Collapse whitespace, cap at 500 chars, and hash the case-folded result."""
    clean = " ".join(content.split())[:MAX_CONTENT]
    return clean, hashlib.sha256(clean.lower().encode()).hexdigest()


class InvalidMemory(ValueError):  # noqa: N818 - reads better as a domain noun
    """The text is empty once whitespace is collapsed."""


def require_content(content: str) -> tuple[str, str]:
    clean, digest = normalise(content)
    if not clean:
        raise InvalidMemory("memory content is empty")
    return clean, digest


# --- cursors -----------------------------------------------------------------------------


def encode_cursor(created_at: datetime, memory_id: UUID) -> str:
    raw = json.dumps([created_at.isoformat(), str(memory_id)])
    return base64.urlsafe_b64encode(raw.encode()).decode()


def decode_cursor(cursor: str) -> tuple[datetime, UUID]:
    try:
        parsed: Any = json.loads(base64.urlsafe_b64decode(cursor.encode()))
        iso, raw_id = parsed
        return datetime.fromisoformat(iso), UUID(raw_id)
    except (ValueError, TypeError, binascii.Error) as exc:
        raise ValueError("invalid cursor") from exc


# --- store -------------------------------------------------------------------------------

_NEAREST_SQL = text(
    """SELECT id, trust, content, 1 - (embedding <=> CAST(:v AS vector)) AS cos FROM memories
WHERE user_id = :uid AND superseded_by IS NULL AND embedding IS NOT NULL
ORDER BY embedding <=> CAST(:v AS vector) LIMIT 1"""
)


_WORD = re.compile(r"\w+(?:[.,:'\u2019-]\w+)*")
_DATE_WORDS = frozenset(
    {
        "monday",
        "tuesday",
        "wednesday",
        "thursday",
        "friday",
        "saturday",
        "sunday",
        "january",
        "february",
        "march",
        "april",
        "june",
        "july",
        "august",
        "september",
        "october",
        "november",
        "december",
        "today",
        "tomorrow",
        "yesterday",
    }
)


def adds_details(new: str, old: str) -> bool:
    """Whether ``new`` has a number, date or name that ``old`` lacks. Such texts can embed almost
    identically ("Gym locker is 1234", "Work locker is 5678"), and merging would lose the new one.

    When unsure this says True: an extra memory can be forgotten, a lost one can't be found."""
    known = {word.casefold() for word in _WORD.findall(old)}
    for i, word in enumerate(_WORD.findall(new)):
        # Facts often start with a capitalised verb ("Prefers tea"), which is not a name.
        name = word[0].isupper() and not (i == 0 and word.endswith("s"))
        detail = name or word.casefold() in _DATE_WORDS or any(c.isdigit() for c in word)
        if detail and word.casefold() not in known:
            return True
    return False


DedupeDecision = Literal["reinforce", "supersede", "skip"]


def vector_dedupe_decision(item_trust: Trust, nearest_trust: str) -> DedupeDecision:
    """What a near-duplicate (cos >= DEDUPE_COS) does to the nearest active row.

    Near is not identical, so trust is never laundered through it: the user's own words
    replace an untrusted row (the row is superseded, not upgraded), and untrusted text never
    touches a trusted row at all."""
    if item_trust == "untrusted":
        return "skip" if nearest_trust == "trusted" else "reinforce"
    return "supersede" if nearest_trust == "untrusted" else "reinforce"


def hash_dedupe_decision(item_trust: Trust, existing_trust: str) -> Literal["reinforce", "skip"]:
    """Identical text: a trusted item may upgrade an untrusted row (the bytes are what the user
    wrote); an untrusted item never reinforces a trusted row."""
    return "skip" if item_trust == "untrusted" and existing_trust == "trusted" else "reinforce"


def reinforce_values(
    item: NewMemory,
    vector: list[float] | None,
    embed_model: str | None,
    now: datetime,
    *,
    upgrade_trust: bool,
) -> dict[str, Any]:
    """SET clause shared by every reinforce path (UPDATE and ON CONFLICT DO UPDATE).

    ``upgrade_trust`` is True only for byte-identical text (the hash path): a trusted item then
    upgrades an untrusted row. Nothing ever downgrades one. A row that still lacks an
    embedding adopts the supplied one.
    """
    values: dict[str, Any] = {
        "salience": func.least(1.0, func.greatest(Memory.salience, item.salience) + REINFORCE_BUMP),
        "updated_at": now,
        "last_recalled_at": now,
    }
    if upgrade_trust and item.trust == "trusted":
        values["trust"] = "trusted"
    if vector is not None:
        values["embed_model"] = case(
            (Memory.embedding.is_(None), embed_model), else_=Memory.embed_model
        )
        values["embedding"] = func.coalesce(
            Memory.embedding, literal(vector, type_=Memory.embedding.type)
        )
    return values


async def _reinforce(
    db: AsyncSession,
    user_id: UUID,
    memory_id: UUID,
    item: NewMemory,
    vector: list[float] | None,
    embed_model: str | None,
    now: datetime,
    *,
    upgrade_trust: bool,
) -> None:
    await db.execute(
        update(Memory)
        .where(Memory.user_id == user_id, Memory.id == memory_id)
        .values(**reinforce_values(item, vector, embed_model, now, upgrade_trust=upgrade_trust))
    )


async def _active_by_hash(db: AsyncSession, user_id: UUID, content_hash: str) -> UUID | None:
    found = await _active_by_hash_trust(db, user_id, content_hash)
    return None if found is None else found[0]


async def _active_by_hash_trust(
    db: AsyncSession, user_id: UUID, content_hash: str
) -> tuple[UUID, str] | None:
    result = await db.execute(
        select(Memory.id, Memory.trust).where(
            Memory.user_id == user_id,
            Memory.content_hash == content_hash,
            Memory.superseded_by.is_(None),
        )
    )
    row = result.first()
    return None if row is None else (row.id, row.trust)


async def _mark_superseded(
    db: AsyncSession, user_id: UUID, old_id: UUID, new_id: UUID, now: datetime
) -> None:
    """The new row takes the old one's place, also its pin."""
    was_pinned = await db.scalar(
        update(Memory)
        .where(Memory.user_id == user_id, Memory.id == old_id, Memory.id != new_id)
        .values(superseded_by=new_id, updated_at=now)
        .returning(Memory.pinned)
    )
    if was_pinned:
        await db.execute(
            update(Memory)
            .where(Memory.user_id == user_id, Memory.id == new_id)
            .values(pinned=True, updated_at=now)
        )


async def _may_supersede(db: AsyncSession, user_id: UUID, item: NewMemory) -> bool:
    """The target must be this user's active memory, and untrusted text never replaces a
    trusted fact (prompt-injection guard)."""
    if item.supersedes is None:
        return False
    result = await db.execute(
        select(Memory.trust).where(
            Memory.user_id == user_id,
            Memory.id == item.supersedes,
            Memory.superseded_by.is_(None),
        )
    )
    old_trust = result.scalar_one_or_none()
    return old_trust is not None and (item.trust == "trusted" or old_trust == "untrusted")


def _row(
    user_id: UUID,
    item: NewMemory,
    content: str,
    content_hash: str,
    vector: list[float] | None,
    embed_model: str | None,
    now: datetime,
) -> dict[str, Any]:
    return {
        "user_id": user_id,
        "kind": item.kind,
        "content": content,
        "content_hash": content_hash,
        "source_channel": item.source_channel,
        "source_message_id": item.source_message_id,
        "trust": item.trust,
        "embedding": vector,
        "embed_model": embed_model if vector is not None else None,
        "salience": item.salience,
        "created_at": now,
        "updated_at": now,
    }


HASH_INDEX = "uq_memories_user_hash"


async def _insert_row(db: AsyncSession, row: dict[str, Any]) -> UUID | None:
    """Insert in a SAVEPOINT. None when another writer just stored the same text (the unique
    index), so the caller merges with that row instead of failing the whole job."""
    try:
        async with db.begin_nested():
            return (
                await db.execute(pg_insert(Memory).values(**row).returning(Memory.id))
            ).scalar_one()
    except IntegrityError as exc:
        if HASH_INDEX not in str(exc.orig):
            raise
        return None


def upsert_statement(
    row: dict[str, Any],
    item: NewMemory,
    vector: list[float] | None,
    embed_model: str | None,
    now: datetime,
) -> Any:
    """INSERT ... ON CONFLICT on the text hash. An untrusted item may only update an untrusted
    row, so a race with a trusted writer cannot touch the trusted row."""
    return (
        pg_insert(Memory)
        .values(**row)
        .on_conflict_do_update(
            index_elements=["user_id", "content_hash"],
            index_where=text("superseded_by IS NULL"),
            set_=reinforce_values(item, vector, embed_model, now, upgrade_trust=True),
            where=None if item.trust == "trusted" else Memory.trust == "untrusted",
        )
        .returning(Memory.id, literal_column("(xmax = 0)", Boolean).label("inserted"))
    )


async def _merge_by_hash(
    db: AsyncSession,
    user_id: UUID,
    item: NewMemory,
    row: dict[str, Any],
    vector: list[float] | None,
    embed_model: str | None,
    now: datetime,
    *,
    retire: UUID | None,
) -> StoreOutcome:
    """Identical-text path. ``retire`` is a row this text replaces (a corrected memory or an
    untrusted near-duplicate): once the text is active it is marked superseded by it."""
    content_hash = str(row["content_hash"])
    found = await _active_by_hash_trust(db, user_id, content_hash)
    if found is not None and hash_dedupe_decision(item.trust, found[1]) == "skip":
        # Untrusted never touches trusted, but the untrusted row it corrects is still wrong.
        if retire is not None:
            await _mark_superseded(db, user_id, retire, found[0], now)
        return StoreOutcome(found[0], "skipped")
    got = (await db.execute(upsert_statement(row, item, vector, embed_model, now))).first()
    if got is None:  # a trusted row won a race and the guard refused the update
        winner = await _active_by_hash(db, user_id, content_hash)
        assert winner is not None
        if retire is not None:
            await _mark_superseded(db, user_id, retire, winner, now)
        return StoreOutcome(winner, "skipped")
    if retire is not None and retire != got.id:
        await _mark_superseded(db, user_id, retire, got.id, now)
    if got.inserted:
        return StoreOutcome(got.id, "superseded" if retire is not None else "inserted")
    return StoreOutcome(got.id, "reinforced")


async def _store_one(
    db: AsyncSession,
    user_id: UUID,
    item: NewMemory,
    vector: list[float] | None,
    embed_model: str | None,
    now: datetime,
    vector_dedupe: bool,
) -> StoreOutcome:
    content, content_hash = require_content(item.content)
    row = _row(user_id, item, content, content_hash, vector, embed_model, now)
    retire: UUID | None = None

    if item.supersedes is not None and await _may_supersede(db, user_id, item):
        if await _active_by_hash(db, user_id, content_hash) is None:
            new_id = await _insert_row(db, row)
            if new_id is not None:
                await _mark_superseded(db, user_id, item.supersedes, new_id, now)
                return StoreOutcome(new_id, "superseded")
        # Same text is active (or just appeared): merge, then retire the corrected row.
        retire = item.supersedes
    elif vector is not None and vector_dedupe:
        nearest = (
            await db.execute(_NEAREST_SQL, {"uid": user_id, "v": to_literal(vector)})
        ).first()
        if (
            nearest is not None
            and float(nearest.cos) >= DEDUPE_COS
            and not adds_details(content, nearest.content)
        ):
            decision = vector_dedupe_decision(item.trust, nearest.trust)
            if decision == "skip":
                return StoreOutcome(nearest.id, "skipped")
            if decision == "reinforce":
                await _reinforce(
                    db, user_id, nearest.id, item, vector, embed_model, now, upgrade_trust=False
                )
                return StoreOutcome(nearest.id, "reinforced")
            # "supersede": keep the user's own text as a new trusted row and retire the
            # untrusted look-alike. If that text is already active, merge and retire anyway.
            if await _active_by_hash(db, user_id, content_hash) is None:
                new_id = await _insert_row(db, row)
                if new_id is not None:
                    await _mark_superseded(db, user_id, nearest.id, new_id, now)
                    return StoreOutcome(new_id, "superseded")
            retire = nearest.id

    out = await _merge_by_hash(db, user_id, item, row, vector, embed_model, now, retire=retire)
    return out


async def store(
    db: AsyncSession,
    *,
    user_id: UUID,
    items: list[NewMemory],
    vectors: list[list[float] | None],
    now: datetime,
    embed_model: str | None = None,
    vector_dedupe: bool = True,
) -> list[StoreOutcome]:
    """Insert, reinforce or supersede each item in order (later items see earlier ones).

    ``vector_dedupe=False`` merges only on identical text: for text the user typed in, where
    close-but-distinct facts ("PIN is 1234" / "PIN is 5678") must stay separate."""
    if len(items) != len(vectors):
        raise ValueError("items and vectors must be the same length")
    return [
        await _store_one(db, user_id, item, vector, embed_model, now, vector_dedupe)
        for item, vector in zip(items, vectors, strict=True)
    ]


# --- read / update / delete --------------------------------------------------------------


def view(m: Memory, now: datetime, *, embedded: bool) -> MemoryView:
    return MemoryView(
        id=m.id,
        kind=m.kind,
        content=m.content,
        trust=m.trust,
        source_channel=m.source_channel,
        pinned=m.pinned,
        salience=m.salience,
        recall_count=m.recall_count,
        created_at=m.created_at,
        last_recalled_at=m.last_recalled_at,
        strength=strength(
            m.salience, m.recall_count, m.created_at, m.last_recalled_at, m.pinned, now, m.trust
        ),
        embedded=embedded,
    )


def _light_select() -> Select[Memory, bool]:
    """Memory rows without the 384-float vector (parsing it per row is wasted work for the
    list, edit and detail paths). ``embedded`` says whether a vector exists."""
    return select(Memory, Memory.embedding.is_not(None).label("embedded")).options(
        defer(Memory.embedding)
    )


async def get(db: AsyncSession, user_id: UUID, memory_id: UUID) -> tuple[Memory, bool] | None:
    """The active memory and its ``embedded`` flag; the vector itself is never loaded."""
    result = await db.execute(
        _light_select().where(
            Memory.user_id == user_id, Memory.id == memory_id, Memory.superseded_by.is_(None)
        )
    )
    row = result.one_or_none()
    if row is None:
        return None
    memory, embedded = row
    return memory, bool(embedded)


async def get_many(db: AsyncSession, user_id: UUID, ids: list[UUID]) -> list[tuple[Memory, bool]]:
    """The active ones among ``ids``, in that order."""
    result = await db.execute(
        _light_select().where(
            Memory.user_id == user_id, Memory.id.in_(ids), Memory.superseded_by.is_(None)
        )
    )
    found = {m.id: (m, bool(embedded)) for m, embedded in result.all()}
    return [found[i] for i in dict.fromkeys(ids) if i in found]


async def list_memories(
    db: AsyncSession,
    user_id: UUID,
    *,
    limit: int,
    cursor: str | None = None,
    kind: str | None = None,
) -> tuple[list[tuple[Memory, bool]], str | None]:
    """Newest first with keyset pagination on ``(created_at, id)``. Returns the next cursor."""
    stmt = _light_select().where(Memory.user_id == user_id, Memory.superseded_by.is_(None))
    if kind is not None:
        stmt = stmt.where(Memory.kind == kind)
    if cursor is not None:
        created_at, last_id = decode_cursor(cursor)
        stmt = stmt.where(
            (Memory.created_at < created_at)
            | ((Memory.created_at == created_at) & (Memory.id < last_id))
        )
    stmt = stmt.order_by(Memory.created_at.desc(), Memory.id.desc()).limit(limit + 1)
    rows = [(memory, bool(embedded)) for memory, embedded in (await db.execute(stmt)).all()]
    if len(rows) <= limit:
        return rows, None
    page = rows[:limit]
    return page, encode_cursor(page[-1][0].created_at, page[-1][0].id)


async def update_memory(
    db: AsyncSession,
    user_id: UUID,
    memory_id: UUID,
    *,
    now: datetime,
    content: str | None = None,
    kind: str | None = None,
    pinned: bool | None = None,
    embedding: list[float] | None = None,
    embed_model: str | None = None,
) -> tuple[Memory, bool] | None:
    """Edit an active memory. New content always replaces the embedding (with ``embedding`` if
    the caller already has one, else NULL so ``missing_embeddings`` picks it up)."""
    found = await get(db, user_id, memory_id)
    if found is None:
        return None
    m, embedded = found
    values: dict[str, Any] = {"updated_at": now}
    if content is not None:
        clean, digest = require_content(content)
        if clean != m.content:
            if digest != m.content_hash and await _active_by_hash(db, user_id, digest) is not None:
                raise DuplicateMemory
            embedded = embedding is not None
            values.update(
                content=clean,
                content_hash=digest,
                embedding=embedding,
                embed_model=embed_model if embedding is not None else None,
            )
    if kind is not None:
        values["kind"] = kind
    if pinned is not None:
        values["pinned"] = pinned
    await db.execute(
        update(Memory).where(Memory.user_id == user_id, Memory.id == memory_id).values(**values)
    )
    await db.refresh(m)
    return m, embedded


_DELETE_SQL = text(
    """WITH RECURSIVE doomed AS (
  SELECT id FROM memories WHERE user_id = :uid AND id = ANY(:ids)
  UNION
  SELECT m.id FROM memories m JOIN doomed d ON m.superseded_by = d.id WHERE m.user_id = :uid)
DELETE FROM memories WHERE user_id = :uid AND id IN (SELECT id FROM doomed) RETURNING id"""
)


async def delete_memories(db: AsyncSession, user_id: UUID, ids: list[UUID]) -> int:
    """Hard delete. Memories this one superseded go too: the FK would otherwise null their
    ``superseded_by`` and bring a forgotten, older version back to life. Returns how many of
    ``ids`` were deleted."""
    if not ids:
        return 0
    deleted = {r.id for r in (await db.execute(_DELETE_SQL, {"uid": user_id, "ids": ids})).all()}
    return len(deleted & set(ids))


_FIRST_SAVED_SQL = text(
    """WITH RECURSIVE chain AS (
  SELECT id, created_at FROM memories WHERE user_id = :uid AND id = ANY(:ids)
  UNION
  SELECT m.id, m.created_at FROM memories m JOIN chain c ON m.superseded_by = c.id
  WHERE m.user_id = :uid)
SELECT min(created_at) FROM chain"""
)


async def first_saved(db: AsyncSession, user_id: UUID, ids: list[UUID]) -> datetime | None:
    """When the oldest version of any of these was saved, corrected ones included."""
    return await db.scalar(_FIRST_SAVED_SQL, {"uid": user_id, "ids": ids})


async def existing_ids(db: AsyncSession, user_id: UUID, ids: list[UUID]) -> set[UUID]:
    """The ones still stored, also when a correction replaced them."""
    found = await db.scalars(select(Memory.id).where(Memory.user_id == user_id, Memory.id.in_(ids)))
    return set(found)


async def missing_embeddings(
    db: AsyncSession, user_id: UUID, limit: int
) -> list[tuple[UUID, str, str]]:
    """``(id, content, content_hash)``; the hash lets ``set_embedding`` detect a later edit."""
    result = await db.execute(
        select(Memory.id, Memory.content, Memory.content_hash)
        .where(
            Memory.user_id == user_id,
            Memory.superseded_by.is_(None),
            Memory.embedding.is_(None),
        )
        .order_by(Memory.created_at)
        .limit(limit)
    )
    return [(r.id, r.content, r.content_hash) for r in result.all()]


async def set_embedding(
    db: AsyncSession,
    user_id: UUID,
    memory_id: UUID,
    vector: list[float],
    model: str,
    content_hash: str,
) -> bool:
    """Back-fill a vector only while the row is still unembedded and its text is still the text
    that was embedded (an edit or a concurrent back-fill in between makes this a no-op)."""
    result = await db.execute(
        update(Memory)
        .where(
            Memory.user_id == user_id,
            Memory.id == memory_id,
            Memory.embedding.is_(None),
            Memory.content_hash == content_hash,
        )
        .values(embedding=vector, embed_model=model)
    )
    return bool(cast(Any, result).rowcount)
