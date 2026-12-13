"""Memory store, hybrid search and MemoryService against real Postgres (pgvector).

Run in CI (service containers); skipped locally without BUDBYTE_TEST_* env.
"""

from __future__ import annotations

import os
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, cast
from uuid import UUID

import pytest
from sqlalchemy import insert, select, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from budbyte_api.db import make_engine, session_factory
from budbyte_api.llm.embeddings import FakeEmbedder
from budbyte_api.llm.types import EmbeddingUnavailable, EmbedResult, LLMGateway, QuotaExhausted
from budbyte_api.memory import store as ms
from budbyte_api.memory.search import search
from budbyte_api.memory.service import MemoryService
from budbyte_api.memory.strength import STRENGTH_SQL, strength
from budbyte_api.memory.types import DuplicateMemory, NewMemory
from budbyte_api.migrate import run_migrations
from budbyte_api.models import Memory
from budbyte_api.queue import Lane
from budbyte_api.redis_keys import RedisKeys

DB_URL = os.environ.get("BUDBYTE_TEST_DATABASE_URL")
REDIS_URL = os.environ.get("BUDBYTE_TEST_REDIS_URL")

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not (DB_URL and REDIS_URL), reason="integration env not configured"),
]

NOW = datetime(2026, 12, 13, 12, 0, tzinfo=UTC)
EMBEDDER = FakeEmbedder()


@dataclass
class Env:
    engine: AsyncEngine
    sessions: async_sessionmaker[AsyncSession]
    user: UUID
    other: UUID


async def _make_user(engine: AsyncEngine) -> UUID:
    uid = uuid.uuid4()
    async with engine.begin() as conn:
        await conn.execute(
            text("INSERT INTO users (id, display_name) VALUES (:u, 'mem-it')"), {"u": uid}
        )
    return uid


@pytest.fixture
async def env() -> AsyncIterator[Env]:
    assert DB_URL
    await run_migrations(DB_URL)
    engine = make_engine(DB_URL)
    user, other = await _make_user(engine), await _make_user(engine)
    try:
        yield Env(engine, session_factory(engine), user, other)
    finally:
        async with engine.begin() as conn:  # memories cascade with the users
            await conn.execute(
                text("DELETE FROM users WHERE id IN (:a, :b)"), {"a": user, "b": other}
            )
        await engine.dispose()


def _item(content: str, **kw: Any) -> NewMemory:
    base: dict[str, Any] = {
        "kind": "fact",
        "content": content,
        "salience": 0.5,
        "trust": "trusted",
        "source_channel": "web",
    }
    return NewMemory(**{**base, **kw})


async def _vec(text_: str) -> list[float]:
    return (await EMBEDDER.embed([text_]))[0]


async def _put(
    env: Env, content: str, *, embed: bool = True, user: UUID | None = None, **kw: Any
) -> UUID:
    vector = await _vec(content) if embed else None
    async with env.sessions() as db, db.begin():
        [out] = await ms.store(
            db,
            user_id=user or env.user,
            items=[_item(content, **kw)],
            vectors=[vector],
            now=NOW,
            embed_model="fake-hash-v1" if embed else None,
        )
    return out.id


async def _find(
    env: Env,
    query: str,
    *,
    vec: list[float] | str | None = "auto",
    user: UUID | None = None,
    touch: bool = False,
    k: int = 5,
    now: datetime = NOW,
) -> list[Any]:
    qvec = await _vec(query) if vec == "auto" else cast(list[float] | None, vec)
    async with env.sessions() as db, db.begin():
        return await search(
            db,
            user_id=user or env.user,
            query=query,
            qvec=qvec,
            k=k,
            min_cos=0.55,
            touch=touch,
            now=now,
        )


# --- Vector type through the ORM / Core (not only raw SQL) --------------------------------


async def test_vector_round_trips_through_orm_insert_and_select(env: Env) -> None:
    vec = await _vec("orm round trip")
    async with env.sessions() as db, db.begin():
        await db.execute(
            insert(Memory).values(
                user_id=env.user,
                kind="fact",
                content="orm round trip",
                content_hash="h-orm",
                source_channel="web",
                embedding=vec,
            )
        )
    async with env.sessions() as db:
        got = (
            await db.execute(select(Memory.embedding).where(Memory.user_id == env.user))
        ).scalar_one()
    assert got is not None
    assert len(got) == 384
    assert got == pytest.approx(vec, abs=1e-5)


# --- strength twin ------------------------------------------------------------------------


async def test_sql_strength_matches_python_on_20_cases(env: Env) -> None:
    cases = [
        (
            (i % 8) / 8,  # exactly representable as float4, so SQL and Python see equal inputs
            i % 5,
            NOW - timedelta(days=3.7 * i),
            None if i % 3 == 0 else NOW - timedelta(days=1.3 * i),
            i % 7 == 0,
        )
        for i in range(20)
    ]
    async with env.sessions() as db, db.begin():
        ids: list[UUID] = []
        for i, (sal, rc, created, recalled, pinned) in enumerate(cases):
            new_id = (
                await db.execute(
                    insert(Memory)
                    .values(
                        user_id=env.user,
                        kind="fact",
                        content=f"strength case {i}",
                        content_hash=f"strength-{i}",
                        source_channel="web",
                        salience=sal,
                        recall_count=rc,
                        created_at=created,
                        last_recalled_at=recalled,
                        pinned=pinned,
                    )
                    .returning(Memory.id)
                )
            ).scalar_one()
            ids.append(new_id)
        for new_id, (sal, rc, created, recalled, pinned) in zip(ids, cases, strict=True):
            sql_value = (
                await db.execute(
                    text(f"SELECT ({STRENGTH_SQL}) FROM memories m WHERE m.id = :id"),  # noqa: S608
                    {"id": new_id, "now": NOW},
                )
            ).scalar_one()
            assert float(sql_value) == pytest.approx(
                strength(sal, rc, created, recalled, pinned, NOW), abs=1e-6
            )


# --- search -------------------------------------------------------------------------------


async def test_keyword_only_hit_without_embeddings(env: Env) -> None:
    mid = await _put(env, "My dentist appointment is on Tuesday", embed=False)
    hits = await _find(env, "when is the dentist?", vec=None)
    assert [h.id for h in hits] == [mid]
    assert hits[0].cos is None


async def test_keyword_hit_in_hybrid_mode_even_when_vector_is_missing(env: Env) -> None:
    mid = await _put(env, "Sister Priya lives in Pune", embed=False)
    assert [h.id for h in await _find(env, "where does Priya live")] == [mid]


async def test_vector_only_hit(env: Env) -> None:
    mid = await _put(env, "I adore hiking in the mountains")
    hits = await _find(env, "zzqx", vec=await _vec("I adore hiking in the mountains"))
    assert [h.id for h in hits] == [mid]
    assert hits[0].cos == pytest.approx(1.0, abs=1e-4)


async def test_weak_vector_match_is_filtered_out(env: Env) -> None:
    await _put(env, "I adore hiking in the mountains")
    assert await _find(env, "zzqx", vec=await _vec("quarterly tax invoice spreadsheet")) == []


async def test_superseded_rows_are_excluded(env: Env) -> None:
    old = await _put(env, "I live in Delhi")
    async with env.sessions() as db, db.begin():
        [out] = await ms.store(
            db,
            user_id=env.user,
            items=[_item("I live in Mumbai", supersedes=old)],
            vectors=[await _vec("I live in Mumbai")],
            now=NOW,
        )
    assert out.action == "superseded"
    hits = await _find(env, "where do I live")
    assert [h.id for h in hits] == [out.id]


async def test_user_isolation(env: Env) -> None:
    mid = await _put(env, "Secret plan about the surprise party")
    assert await _find(env, "surprise party", user=env.other) == []
    assert await _find(env, "surprise party", vec=None, user=env.other) == []
    async with env.sessions() as db, db.begin():
        assert await ms.get(db, env.other, mid) is None
        assert await ms.update_memory(db, env.other, mid, now=NOW, pinned=True) is None
        assert await ms.delete_memories(db, env.other, [mid]) == 0
        assert await ms.list_memories(db, env.other, limit=10) == ([], None)
        assert await ms.missing_embeddings(db, env.other, 10) == []
    assert [h.id for h in await _find(env, "surprise party")] == [mid]


async def test_pinned_outranks_a_stale_memory_at_similar_rrf(env: Env) -> None:
    stale = await _put(env, "gym membership renews in spring")
    pinned = await _put(env, "gym locker code is memorised", pinned=True)
    async with env.sessions() as db, db.begin():
        await db.execute(
            text("UPDATE memories SET created_at = :old WHERE id = :id"),
            {"old": NOW - timedelta(days=3650), "id": stale},
        )
    hits = await _find(env, "gym")
    assert [h.id for h in hits][:2] == [pinned, stale]
    assert hits[0].strength == 1.0
    assert hits[1].strength == pytest.approx(0.05)


async def test_touch_updates_counters_and_untouched_search_does_not(env: Env) -> None:
    mid = await _put(env, "Passport is in the blue drawer")
    await _find(env, "passport", touch=False)
    later = NOW + timedelta(hours=1)
    await _find(env, "passport", touch=True, now=later)
    async with env.sessions() as db:
        row = (await db.execute(select(Memory).where(Memory.id == mid))).scalar_one()
    assert row.recall_count == 1
    assert row.last_recalled_at == later


# --- store --------------------------------------------------------------------------------


async def test_same_content_reinforces_instead_of_duplicating(env: Env) -> None:
    first = await _put(env, "I take my coffee black", embed=False)
    async with env.sessions() as db, db.begin():
        [out] = await ms.store(
            db,
            user_id=env.user,
            items=[_item("  i TAKE my coffee   black ", salience=0.9)],
            vectors=[None],
            now=NOW + timedelta(days=1),
        )
    assert (out.id, out.action) == (first, "reinforced")


async def test_near_duplicate_vector_reinforces_and_bumps_salience(env: Env) -> None:
    first = await _put(env, "I take my coffee black")
    same_vec = await _vec("I take my coffee black")
    async with env.sessions() as db, db.begin():
        [out] = await ms.store(
            db,
            user_id=env.user,
            items=[_item("Coffee: black, no sugar", salience=0.5)],
            vectors=[same_vec],
            now=NOW,
        )
        row = await ms.get(db, env.user, first)
    assert (out.id, out.action) == (first, "reinforced")
    assert row is not None
    assert row.salience == pytest.approx(0.6)


async def test_superseding_with_text_that_is_already_active_reinforces(env: Env) -> None:
    keep = await _put(env, "I live in Mumbai")
    old = await _put(env, "I live in Delhi")
    async with env.sessions() as db, db.begin():
        [out] = await ms.store(
            db,
            user_id=env.user,
            items=[_item("I live in Mumbai", supersedes=old)],
            vectors=[None],
            now=NOW,
        )
        old_row = await ms.get(db, env.user, old)
    assert (out.id, out.action) == (keep, "reinforced")
    assert old_row is not None  # nothing was superseded


async def test_untrusted_never_supersedes_trusted(env: Env) -> None:
    trusted = await _put(env, "I live in Delhi")
    async with env.sessions() as db, db.begin():
        [out] = await ms.store(
            db,
            user_id=env.user,
            items=[_item("I live on Mars", trust="untrusted", supersedes=trusted)],
            vectors=[None],
            now=NOW,
        )
        still_active = await ms.get(db, env.user, trusted)
    assert out.action == "inserted"
    assert still_active is not None


async def test_cannot_supersede_another_users_memory(env: Env) -> None:
    theirs = await _put(env, "I live in Delhi", user=env.other)
    async with env.sessions() as db, db.begin():
        [out] = await ms.store(
            db,
            user_id=env.user,
            items=[_item("I live in Pune", supersedes=theirs)],
            vectors=[None],
            now=NOW,
        )
        theirs_row = await ms.get(db, env.other, theirs)
    assert out.action == "inserted"
    assert theirs_row is not None


async def test_list_paginates_newest_first_with_kind_filter(env: Env) -> None:
    ids: list[UUID] = []
    for i in range(5):
        async with env.sessions() as db, db.begin():
            [out] = await ms.store(
                db,
                user_id=env.user,
                items=[_item(f"fact number {i}", kind="place" if i % 2 else "fact")],
                vectors=[None],
                now=NOW + timedelta(minutes=i),
            )
        ids.append(out.id)
    async with env.sessions() as db, db.begin():
        page1, cur = await ms.list_memories(db, env.user, limit=2)
        page2, cur2 = await ms.list_memories(db, env.user, limit=2, cursor=cur)
        page3, cur3 = await ms.list_memories(db, env.user, limit=2, cursor=cur2)
        places, _ = await ms.list_memories(db, env.user, limit=10, kind="place")
    assert [m.id for m in page1 + page2 + page3] == ids[::-1]
    assert cur is not None
    assert cur3 is None
    assert [m.id for m in places] == [ids[3], ids[1]]


async def test_update_content_resets_embedding_and_rejects_duplicates(env: Env) -> None:
    a = await _put(env, "Alpha fact")
    await _put(env, "Beta fact")
    async with env.sessions() as db, db.begin():
        row = await ms.update_memory(db, env.user, a, now=NOW, content="Alpha fact, revised")
        assert row is not None
        assert row.content == "Alpha fact, revised"
        assert row.embedding is None
        assert [i for i, _ in await ms.missing_embeddings(db, env.user, 10)] == [a]
        await ms.set_embedding(db, env.user, a, await _vec("Alpha fact, revised"), "fake-hash-v1")
        assert await ms.missing_embeddings(db, env.user, 10) == []
    with pytest.raises(DuplicateMemory):
        async with env.sessions() as db, db.begin():
            await ms.update_memory(db, env.user, a, now=NOW, content="beta   FACT")


async def test_delete_also_removes_older_versions_so_they_cannot_resurface(env: Env) -> None:
    old = await _put(env, "I live in Delhi")
    async with env.sessions() as db, db.begin():
        [out] = await ms.store(
            db,
            user_id=env.user,
            items=[_item("I live in Mumbai", supersedes=old)],
            vectors=[None],
            now=NOW,
        )
        assert await ms.delete_memories(db, env.user, [out.id]) == 1
    async with env.sessions() as db:
        left = (await db.execute(select(Memory.id).where(Memory.user_id == env.user))).all()
    assert left == []


# --- MemoryService ------------------------------------------------------------------------


class _Gateway:
    def __init__(self, fail: Exception | None = None) -> None:
        self.fail = fail

    async def embed(self, texts: list[str], *, user_id: str | None, lane: Lane) -> EmbedResult:
        if self.fail is not None:
            raise self.fail
        return EmbedResult(
            vectors=await EMBEDDER.embed(texts), model=EMBEDDER.model, provider="fake"
        )


def _svc(env: Env, gateway: _Gateway | None = None) -> MemoryService:
    return MemoryService(
        env.sessions,
        cast(LLMGateway, cast(Any, gateway or _Gateway())),
        True,
        cast(Any, None),
        RedisKeys("t:"),
        lambda: NOW,
    )


async def test_service_add_recall_edit_list_forget(env: Env) -> None:
    svc = _svc(env)
    added = await svc.add_manual(env.user, "My wifi password is on the fridge", "fact")
    assert added.embedded
    assert added.trust == "trusted"

    hits = await svc.recall(env.user, "wifi password", k=5)
    assert [h.id for h in hits] == [added.id]

    edited = await svc.edit(
        env.user, added.id, content="Wifi password is under the router", pinned=True
    )
    assert edited is not None
    assert edited.embedded
    assert edited.pinned
    assert await svc.edit(env.user, uuid.uuid4(), pinned=True) is None

    rows, cursor = await svc.list(env.user)
    assert [r.id for r in rows] == [added.id]
    assert cursor is None

    assert await svc.forget(env.user, [added.id]) == 1
    assert await svc.recall(env.user, "wifi password", k=5) == []


@pytest.mark.parametrize("exc", [EmbeddingUnavailable("down"), QuotaExhausted("no_llm")])
async def test_service_falls_back_to_keyword_search_when_embeddings_fail(
    env: Env, exc: Exception
) -> None:
    mid = await _put(env, "Dentist appointment on Tuesday")
    svc = _svc(env, _Gateway(fail=exc))
    assert [h.id for h in await svc.recall(env.user, "dentist", k=5)] == [mid]
    added = await svc.add_manual(env.user, "Bring the blue folder", "fact")
    assert not added.embedded  # stored with NULL; missing_embeddings back-fills it
    edited = await svc.edit(env.user, added.id, content="Bring the red folder")
    assert edited is not None
    assert not edited.embedded
