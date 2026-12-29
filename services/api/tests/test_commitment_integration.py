"""Commitment store against real Postgres. Runs in CI; skipped without BUDBYTE_TEST_* env."""

from __future__ import annotations

import asyncio
import os
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, cast
from uuid import UUID

import fakeredis
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from budbyte_api.commitments import store
from budbyte_api.commitments.types import (
    DuplicateCommitment,
    InvalidCommitment,
    NewCommitment,
    RepeatRule,
)
from budbyte_api.db import make_engine, session_factory
from budbyte_api.memory.episodes import PgEpisodeStore
from budbyte_api.memory.store import decode_cursor
from budbyte_api.migrate import run_migrations
from budbyte_api.models import Commitment
from budbyte_api.nudges import activity, index, prefs
from budbyte_api.nudges.prefs import NudgePrefs
from budbyte_api.redis_keys import RedisKeys

DB_URL = os.environ.get("BUDBYTE_TEST_DATABASE_URL")
pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not DB_URL, reason="integration env not configured"),
]
NOW = datetime(2026, 12, 28, 9, 0, tzinfo=UTC)  # a Monday
DUE = NOW + timedelta(hours=5)


@dataclass
class Env:
    engine: AsyncEngine
    sessions: async_sessionmaker[AsyncSession]
    user: UUID
    other: UUID

    async def add(self, title: str = "Call Sam", **kw: Any) -> tuple[Commitment, bool]:
        base: dict[str, Any] = {"title": title, "source_channel": "web", "origin": "manual"}
        user = kw.pop("user", self.user)
        async with self.sessions() as db, db.begin():
            return await store.create(db, user, NewCommitment(**{**base, **kw}), now=NOW)

    async def fetch(self, cid: UUID) -> Commitment | None:
        async with self.sessions() as db:
            return await store.get(db, self.user, cid)

    async def complete(self, cid: UUID, now: datetime = NOW) -> Any:
        async with self.sessions() as db, db.begin():
            return await store.complete(db, self.user, cid, now=now, tz="UTC")


@pytest.fixture
async def env() -> AsyncIterator[Env]:
    assert DB_URL
    await run_migrations(DB_URL)
    engine = make_engine(DB_URL)
    ids = [uuid.uuid4(), uuid.uuid4()]
    async with engine.begin() as conn:
        for uid in ids:
            await conn.execute(
                text("INSERT INTO users (id, display_name) VALUES (:u, 'todo-it')"), {"u": uid}
            )
    try:
        yield Env(engine, session_factory(engine), ids[0], ids[1])
    finally:
        async with engine.begin() as conn:
            await conn.execute(text("DELETE FROM users WHERE id = ANY(:ids)"), {"ids": ids})
        await engine.dispose()


async def test_create_is_idempotent_until_done(env: Env) -> None:
    first, created = await env.add(due_at=DUE, due_kind="datetime")
    assert created
    assert first.next_nudge_at == DUE
    again, created = await env.add("call  sam", due_at=DUE, due_kind="datetime")
    assert (again.id, created) == (first.id, False)
    await env.complete(first.id)
    third, created = await env.add(due_at=DUE, due_kind="datetime")
    assert created
    assert third.id != first.id


async def test_creating_works_with_a_cached_plan(env: Env) -> None:
    """Postgres switches to a generic plan after a few runs; the upsert must survive it."""
    async with env.sessions() as db, db.begin():
        await db.execute(text("SET LOCAL plan_cache_mode = force_generic_plan"))
        new = NewCommitment("Pay rent", "web", "manual")
        first, created = await store.create(db, env.user, new, now=NOW)
        again, repeated = await store.create(db, env.user, new, now=NOW)
    assert (created, repeated, again.id) == (True, False, first.id)


async def test_concurrent_creates_make_one_row(env: Env) -> None:
    got = await asyncio.gather(*(env.add("Pay rent") for _ in range(4)))
    assert len({row.id for row, _ in got}) == 1
    assert sum(created for _, created in got) == 1


async def test_everything_is_scoped_to_the_user(env: Env) -> None:
    row, _ = await env.add()
    async with env.sessions() as db, db.begin():
        assert await store.get(db, env.other, row.id) is None
        assert await store.update(db, env.other, row.id, {"title": "x"}, now=NOW) is None
        assert await store.snooze(db, env.other, row.id, DUE, now=NOW) is None
        assert await store.complete(db, env.other, row.id, now=NOW, tz="UTC") is None
        assert await store.reopen(db, env.other, row.id, now=NOW) is None
        assert await store.remove(db, env.other, row.id) is False
        await store.mark_nudged(db, env.other, [row.id], now=NOW)
        assert await store.list_unfinished(db, env.other, limit=10) == []
    kept = await env.fetch(row.id)
    assert kept is not None
    assert (kept.title, kept.status, kept.nudge_count) == ("Call Sam", "open", 0)


async def test_a_repeat_creates_exactly_one_next_occurrence(env: Env) -> None:
    rule = RepeatRule(freq="daily", time="14:00")
    row, _ = await env.add("Take pills", due_at=DUE, due_kind="datetime", recurrence=rule)
    results = await asyncio.gather(*(env.complete(row.id) for _ in range(3)))
    following = [nxt for _, nxt in results if nxt is not None]
    assert len(following) == 1
    assert following[0].due_at == DUE + timedelta(days=1)
    assert following[0].next_nudge_at == DUE + timedelta(days=1)


async def test_an_overdue_repeat_skips_the_missed_days(env: Env) -> None:
    rule = RepeatRule(freq="daily", time="14:00")
    row, _ = await env.add("Take pills", due_at=DUE, due_kind="datetime", recurrence=rule)
    _, nxt = await env.complete(row.id, NOW + timedelta(days=3))
    assert nxt.due_at == DUE + timedelta(days=3)


async def test_reopen_removes_the_untouched_next_occurrence(env: Env) -> None:
    rule = RepeatRule(freq="daily", time="14:00")
    row, _ = await env.add("Take pills", due_at=DUE, due_kind="datetime", recurrence=rule)
    _, nxt = await env.complete(row.id)
    async with env.sessions() as db, db.begin():
        got = await store.reopen(db, env.user, row.id, now=NOW)
    assert got is not None
    assert got[1] == nxt.id
    assert (got[0].status, got[0].next_nudge_at) == ("open", DUE)
    assert await env.fetch(nxt.id) is None


async def test_reopen_refuses_to_duplicate(env: Env) -> None:
    row, _ = await env.add("Pay rent")
    await env.complete(row.id)
    await env.add("Pay rent")
    with pytest.raises(DuplicateCommitment):
        async with env.sessions() as db, db.begin():
            await store.reopen(db, env.user, row.id, now=NOW)


async def test_update_moves_the_nudge_and_ends_a_snooze(env: Env) -> None:
    row, _ = await env.add(due_at=DUE, due_kind="datetime")
    later = DUE + timedelta(days=1)
    async with env.sessions() as db, db.begin():
        snoozed = await store.snooze(db, env.user, row.id, DUE + timedelta(hours=1), now=NOW)
        assert snoozed is not None
        assert (snoozed.status, snoozed.next_nudge_at) == ("snoozed", DUE + timedelta(hours=1))
    async with env.sessions() as db, db.begin():
        moved = await store.update(
            db, env.user, row.id, {"due_at": later, "due_kind": "datetime"}, now=NOW
        )
        assert moved is not None
        assert (moved.status, moved.snoozed_until, moved.next_nudge_at) == ("open", None, later)
    async with env.sessions() as db, db.begin():
        undated = await store.update(
            db, env.user, row.id, {"due_at": None, "due_kind": "none"}, now=NOW
        )
        assert undated is not None
        assert undated.next_nudge_at is None


async def test_a_repeat_follows_a_gained_or_lost_time(env: Env) -> None:
    rule = RepeatRule(freq="daily", time="14:00")
    row, _ = await env.add(due_at=DUE, due_kind="datetime", recurrence=rule)
    midnight = NOW.replace(hour=0)

    async def change(due_at: datetime, due_kind: str) -> Any:
        due = {"due_at": due_at, "due_kind": due_kind}
        async with env.sessions() as db, db.begin():
            saved = await store.update(db, env.user, row.id, due, now=NOW, tz="UTC")
            assert saved is not None
            return saved.recurrence

    assert await change(midnight, "date") == {"freq": "daily"}
    assert await change(NOW + timedelta(hours=9), "datetime") == {"freq": "daily", "time": "18:00"}


async def test_bad_changes_are_rejected(env: Env) -> None:
    row, _ = await env.add()
    await env.add("Pay rent")
    async with env.sessions() as db, db.begin():
        with pytest.raises(InvalidCommitment):
            await store.update(db, env.user, row.id, {"due_at": DUE, "due_kind": "none"}, now=NOW)
        with pytest.raises(InvalidCommitment):
            await store.update(
                db, env.user, row.id, {"recurrence": RepeatRule(freq="daily")}, now=NOW
            )
    with pytest.raises(DuplicateCommitment):
        async with env.sessions() as db, db.begin():
            await store.update(db, env.user, row.id, {"title": "pay rent"}, now=NOW)


async def test_mark_nudged_clears_only_what_is_due(env: Env) -> None:
    row, _ = await env.add(due_at=DUE, due_kind="datetime")
    async with env.sessions() as db, db.begin():
        await store.mark_nudged(db, env.user, [row.id], now=NOW)  # mentioned early
    kept = await env.fetch(row.id)
    assert kept is not None
    assert (kept.next_nudge_at, kept.nudge_count) == (DUE, 1)
    async with env.sessions() as db, db.begin():
        await store.mark_nudged(db, env.user, [row.id], now=DUE)
    kept = await env.fetch(row.id)
    assert kept is not None
    assert (kept.next_nudge_at, kept.nudge_count) == (None, 2)


async def test_checkin_queries(env: Env) -> None:
    today, _ = await env.add("today", due_at=DUE, due_kind="datetime")
    overdue, _ = await env.add("late", due_at=NOW - timedelta(days=2), due_kind="date")
    await env.add("tomorrow", due_at=NOW + timedelta(days=1), due_kind="date")
    quiet, _ = await env.add("someday")
    async with env.sessions() as db:
        end = NOW.replace(hour=0) + timedelta(days=1)
        start = NOW.replace(hour=0)
        due = await store.list_due(db, env.user, today=start, before=end, limit=5)
        assert [r.id for r in due] == [today.id, overdue.id]  # today is never crowded out
        assert await store.quiet_undated(db, env.user, now=NOW + timedelta(days=6)) is None
        found = await store.quiet_undated(db, env.user, now=NOW + timedelta(days=8))
        assert found is not None
        assert found.id == quiet.id


async def test_prefs_roundtrip_ensure_and_timezone_move(env: Env) -> None:
    async with env.sessions() as db, db.begin():
        assert await prefs.load(db, env.user) == NudgePrefs()
        first = await prefs.ensure(db, env.user, tz="UTC", now=NOW)
        assert first == datetime(2026, 12, 29, 8, 30, tzinfo=UTC)
        assert await prefs.ensure(db, env.user, tz="UTC", now=NOW) is None
        mine = NudgePrefs(tone="direct", checkin_time="10:00", paused_until=DUE)
        await prefs.save(db, env.user, mine, tz="UTC", now=NOW)
        assert await prefs.load(db, env.user) == mine
        moved = await prefs.reschedule_checkin(db, env.user, tz="Asia/Dubai", now=NOW)
        assert moved == datetime(2026, 12, 29, 6, 0, tzinfo=UTC)
        assert await prefs.reschedule_checkin(db, env.other, tz="UTC", now=NOW) is None


async def test_a_zone_change_keeps_dates_and_moments(env: Env) -> None:
    dated, _ = await env.add("dated", due_at=datetime(2026, 12, 30, tzinfo=UTC), due_kind="date")
    timed, _ = await env.add("timed", due_at=DUE, due_kind="datetime")
    async with env.sessions() as db, db.begin():
        await store.rebase_dates(db, env.user, old_tz="UTC", new_tz="America/New_York", now=NOW)
    a, b = await env.fetch(dated.id), await env.fetch(timed.id)
    assert a is not None
    assert b is not None
    assert a.due_at == datetime(2026, 12, 30, 5, 0, tzinfo=UTC)
    assert b.due_at == DUE


async def test_only_nudges_past_their_own_time_are_released(env: Env) -> None:
    until = DUE + timedelta(days=30)
    held, _ = await env.add("held", due_at=DUE, due_kind="datetime")
    meant, _ = await env.add("meant for then", due_at=until, due_kind="datetime")
    async with env.sessions() as db, db.begin():
        await store.defer_nudge(db, env.user, held.id, until)
    later = DUE + timedelta(days=1)
    async with env.sessions() as db, db.begin():
        entries = await store.release_held(db, env.user, now=later)
    assert [(e.commitment_id, e.at) for e in entries] == [(held.id, later)]
    kept = await env.fetch(meant.id)
    assert kept is not None
    assert kept.next_nudge_at == until


async def test_resuming_brings_back_what_the_pause_folded_away(env: Env) -> None:
    """Issue 30: a folded nudge has no time any more, so it must be found by its due time."""
    since, now = DUE - timedelta(hours=9), DUE + timedelta(minutes=20)
    missed, _ = await env.add("missed", due_at=DUE, due_kind="datetime")
    told, _ = await env.add("told", due_at=DUE - timedelta(minutes=5), due_kind="datetime")
    older, _ = await env.add("older", due_at=since - timedelta(hours=1), due_kind="datetime")
    dated, _ = await env.add("dated", due_at=since, due_kind="date")
    finished, _ = await env.add("finished", due_at=DUE, due_kind="datetime")
    async with env.sessions() as db, db.begin():
        for row in (missed, told, older, dated, finished):
            await store.fold(db, env.user, row.id)
        await store.mark_nudged(db, env.user, [told.id], now=DUE)
        await store.complete(db, env.user, finished.id, now=DUE, tz="UTC")
    async with env.sessions() as db, db.begin():
        assert await store.release_held(db, env.user, now=now) == []
        entries = await store.release_held(db, env.user, now=now, missed_since=since)
    assert [(e.commitment_id, e.at) for e in entries] == [(missed.id, now)]


async def test_a_summary_finds_the_todos_its_messages_added(env: Env) -> None:
    stretch, _ = await env.add("stretch", source_message_id="m1")
    await env.add("other chat", source_message_id="m2")
    async with env.sessions() as db, db.begin():
        await store.complete(db, env.user, stretch.id, now=DUE, tz="UTC")
    episodes = PgEpisodeStore(env.sessions)
    assert await episodes.todo_titles(env.user, ["m1", "m3"]) == ["stretch"]
    assert await episodes.todo_titles(env.other, ["m1"]) == []


async def test_a_change_during_a_reconcile_is_not_overwritten(
    env: Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    redis, keys = fakeredis.FakeAsyncRedis(decode_responses=True), RedisKeys("t:")
    row, _ = await env.add(due_at=DUE, due_kind="datetime")
    member = f"c:{env.user}:{row.id}"
    moved, reads = DUE + timedelta(hours=2), 0

    async def wanted(_db: Any) -> dict[str, int]:
        nonlocal reads
        reads += 1
        if reads == 1:  # read, and then the user moves it before the index is written
            await redis.zadd(keys.nudge_due(), {member: index.score(moved)})
            return {member: index.score(DUE)}
        return {member: index.score(moved)}

    monkeypatch.setattr(index, "_wanted", wanted)
    async with env.sessions() as db:
        await index.reconcile(db, cast(Any, redis), keys)
    assert reads == 2
    assert await redis.zscore(keys.nudge_due(), member) == index.score(moved)


async def test_reconcile_repairs_the_index(env: Env) -> None:
    redis, keys = fakeredis.FakeAsyncRedis(decode_responses=True), RedisKeys("t:")
    row, _ = await env.add(due_at=DUE, due_kind="datetime")
    await env.add("undated")
    async with env.sessions() as db, db.begin():
        checkin = await prefs.ensure(db, env.user, tz="UTC", now=NOW)
    assert checkin is not None
    await redis.zadd(keys.nudge_due(), {f"c:{env.user}:{uuid.uuid4()}": 1})  # stale
    async with env.sessions() as db:
        await index.reconcile(db, redis, keys)
    held: list[Any] = await cast(Any, redis).zrange(keys.nudge_due(), 0, -1, withscores=True)
    mine = {m: s for m, s in held if str(env.user) in m}
    assert mine == {
        f"c:{env.user}:{row.id}": index.score(DUE),
        f"k:{env.user}": index.score(checkin),
    }


async def test_pages_cover_everything_once(env: Env) -> None:
    ids = [(await env.add(f"T{i}"))[0].id for i in range(5)]  # all created at the same moment
    for i, cid in enumerate(ids[:2]):
        await env.complete(cid, NOW + timedelta(hours=i))
    await env.add("Not mine", user=env.other)
    async with env.sessions() as db:
        seen: list[UUID] = []
        after = None
        while True:
            rows, after = await store.page(db, env.user, done=False, limit=2, after=after)
            seen += [r.id for r in rows]
            if after is None:
                break
        assert sorted(seen) == sorted(ids[2:])
        done, _ = await store.page(db, env.user, done=True, limit=5, after=None)
        assert [r.id for r in done] == [ids[1], ids[0]]  # latest finished first


async def test_todos_are_found_by_the_message_that_added_them(env: Env) -> None:
    kept, _ = await env.add("A", source_message_id="m1")
    done, _ = await env.add("B", source_message_id="m1")
    await env.complete(done.id)
    await env.add("C", source_message_id="m1", user=env.other)
    async with env.sessions() as db:
        rows = await store.from_messages(db, env.user, ["m1", "m2"])
        assert [r.id for r in rows] == [kept.id]
        assert await store.from_messages(db, env.user, []) == []


async def test_activity_pages(env: Env) -> None:
    async with env.sessions() as db, db.begin():
        for i in range(3):
            at = NOW + timedelta(minutes=i)
            await activity.add(db, env.user, at=at, kind="nudge", title=f"N{i}", channel="web")
        first, cursor = await activity.page(db, env.user, limit=2, after=None)
        assert [r.title for r in first] == ["N2", "N1"]
        assert cursor is not None
        rest, end = await activity.page(db, env.user, limit=2, after=decode_cursor(cursor))
        assert ([r.title for r in rest], end) == (["N0"], None)
        assert await activity.page(db, env.other, limit=2, after=None) == ([], None)
