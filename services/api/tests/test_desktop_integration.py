"""Desktop actions against real Postgres. Runs in CI; skipped without BUDBYTE_TEST_* env."""

from __future__ import annotations

import asyncio
import os
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from uuid import UUID

import fakeredis
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from budbyte_api.db import make_engine, session_factory
from budbyte_api.desktop import presence, store
from budbyte_api.desktop.service import Asked, Started
from budbyte_api.migrate import run_migrations
from budbyte_api.models import DesktopAction, Device, User
from budbyte_api.nudges import index
from budbyte_api.redis_keys import RedisKeys
from budbyte_api.routes.devices import desktop_service
from budbyte_protocol.actions import FindFile, Lock, OpenSite, Volume

DB_URL = os.environ.get("BUDBYTE_TEST_DATABASE_URL")
pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not DB_URL, reason="integration env not configured"),
]
NOW = datetime(2026, 12, 31, 9, 0, tzinfo=UTC)
SOON = NOW + timedelta(seconds=5)


@dataclass
class Env:
    engine: AsyncEngine
    sessions: async_sessionmaker[AsyncSession]
    user: UUID
    other: UUID
    device: UUID

    async def ask(self, **kw: Any) -> DesktopAction:
        base: dict[str, Any] = {
            "action": Lock(),
            "summary": "Lock the screen",
            "detail": "Lock",
            "reason": "lock my pc",
            "channel": "telegram",
            "now": NOW,
        }
        async with self.sessions() as db, db.begin():
            return await store.create(db, self.user, self.device, **{**base, **kw})

    async def move(self, aid: UUID, to: store.Status, **kw: Any) -> DesktopAction | None:
        base: dict[str, Any] = {"user_id": self.user, "now": SOON}
        async with self.sessions() as db, db.begin():
            return await store.move(db, aid, to=to, **{**base, **kw})


@pytest.fixture
async def env() -> AsyncIterator[Env]:
    assert DB_URL
    await run_migrations(DB_URL)
    engine = make_engine(DB_URL)
    sessions = session_factory(engine)
    ids = [uuid.uuid4(), uuid.uuid4()]
    async with sessions() as db, db.begin():
        for uid in ids:
            await db.execute(
                text("INSERT INTO users (id, display_name) VALUES (:u, 'pc-it')"), {"u": uid}
            )
        device = await store.add_device(db, ids[0], name="Desk PC", public_key="k", now=NOW)
    try:
        yield Env(engine, sessions, ids[0], ids[1], device.id)
    finally:
        async with engine.begin() as conn:
            await conn.execute(text("DELETE FROM users WHERE id = ANY(:ids)"), {"ids": ids})
        await engine.dispose()


async def test_two_taps_at_once_approve_once(env: Env) -> None:
    row = await env.ask()
    got = await asyncio.gather(env.move(row.id, "approved"), env.move(row.id, "approved"))
    assert sorted(r is None for r in got) == [False, True]


async def test_somebody_else_cannot_answer(env: Env) -> None:
    row = await env.ask()
    assert await env.move(row.id, "approved", user_id=env.other) is None
    assert await env.move(row.id, "approved") is not None


async def test_an_old_question_cannot_be_approved(env: Env) -> None:
    row = await env.ask()
    assert row.expires_at == NOW + store.ASK_FOR
    assert await env.move(row.id, "approved", now=row.expires_at) is None


async def test_an_approval_not_picked_up_in_a_minute_never_runs(env: Env) -> None:
    row = await env.ask()
    await env.move(row.id, "approved")
    late = SOON + store.SEND_WITHIN
    assert await env.move(row.id, "sent", now=late) is None
    async with env.sessions() as db, db.begin():
        assert await store.sendable(db, env.device, late) == []
        assert [r.id for r in await store.expire_old(db, env.user, late)] == [row.id]
    async with env.sessions() as db:
        found = await store.get(db, env.user, row.id)
    assert found is not None
    assert found.status == "expired"


async def test_an_order_without_an_answer_becomes_unknown_and_a_late_one_counts(env: Env) -> None:
    row = await env.ask()
    await env.move(row.id, "approved")
    await env.move(row.id, "sent")
    await env.move(row.id, "running")
    async with env.sessions() as db, db.begin():
        assert await store.expire_old(db, env.user, SOON + timedelta(minutes=1)) == []
        old = await store.expire_old(db, env.user, SOON + store.ANSWER_WITHIN)
    assert [(r.id, r.status) for r in old] == [(row.id, "unknown")]
    done = await env.move(row.id, "done", now=SOON + timedelta(hours=1), result_code="ok")
    assert done is not None
    assert (done.status, done.result_code) == ("done", "ok")
    assert await env.move(row.id, "failed") is None


async def test_an_order_the_pc_never_took_is_closed_sooner(env: Env) -> None:
    row = await env.ask()
    await env.move(row.id, "approved")
    await env.move(row.id, "sent")
    async with env.sessions() as db, db.begin():
        assert await store.expire_old(db, env.user, SOON + timedelta(seconds=89)) == []
        (closed,) = await store.expire_old(db, env.user, SOON + store.START_WITHIN)
        assert (closed.status, closed.result_code) == ("unknown", "no_answer")


async def test_only_what_a_paired_and_running_pc_may_do_is_sendable(env: Env) -> None:
    row = await env.ask(action=FindFile(query="März.pdf"))
    await env.move(row.id, "approved")
    async with env.sessions() as db, db.begin():
        assert [r.id for r in await store.sendable(db, env.device, SOON)] == [row.id]
        assert await store.set_paused(db, env.user, env.device, True) is not None
        assert await store.sendable(db, env.device, SOON) == []
        await store.set_paused(db, env.user, env.device, False)
        assert await store.set_paused(db, env.other, env.device, True) is None
        assert await store.revoke(db, env.other, env.device, SOON) is False
        assert await store.revoke(db, env.user, env.device, SOON) is True
        assert await store.sendable(db, env.device, SOON) == []
        assert await store.devices(db, env.user) == []


async def test_a_grant_is_for_one_thing_on_one_pc(env: Env) -> None:
    async with env.sessions() as db, db.begin():
        for _ in range(2):  # the second changes nothing
            await store.grant(db, env.user, env.device, OpenSite(name="budbyte"))
        assert await store.granted(db, env.user, env.device, OpenSite(name="budbyte"))
        assert not await store.granted(db, env.user, env.device, OpenSite(name="bank"))
        assert not await store.granted(db, env.user, env.device, Lock())
        assert not await store.granted(db, env.other, env.device, OpenSite(name="budbyte"))
        await store.revoke(db, env.user, env.device, SOON)
        assert not await store.granted(db, env.user, env.device, OpenSite(name="budbyte"))


async def test_the_next_deadline_follows_the_state(env: Env) -> None:
    async def next_one() -> datetime | None:
        async with env.sessions() as db:
            found = await store.deadlines(db, env.user)
            assert found.get(env.user) == (await store.deadlines(db)).get(env.user)
            assert await store.deadlines(db, env.other) == {}
        return found.get(env.user)

    assert await next_one() is None
    row = await env.ask()
    assert await next_one() == NOW + store.ASK_FOR
    await env.move(row.id, "approved")
    assert await next_one() == SOON + store.SEND_WITHIN
    await env.move(row.id, "sent")
    assert await next_one() == SOON + store.START_WITHIN
    await env.move(row.id, "running")
    assert await next_one() == SOON + store.ANSWER_WITHIN
    await env.move(row.id, "done")
    assert await next_one() is None


async def test_a_rebuilt_index_keeps_the_deadlines(env: Env) -> None:
    redis, keys = fakeredis.FakeAsyncRedis(decode_responses=True), RedisKeys("t:")
    await env.ask()
    async with env.sessions() as db:
        await index.reconcile(db, redis, keys)
    due = await redis.zscore(keys.nudge_due(), f"d:{env.user}")
    assert due == (NOW + store.ASK_FOR).timestamp()


async def test_the_service_as_the_routes_build_it(env: Env) -> None:
    redis, keys = fakeredis.FakeAsyncRedis(decode_responses=True), RedisKeys("t:")
    settings = SimpleNamespace(desktop_access="all")
    state = SimpleNamespace(engine=env.engine, redis=redis, keys=keys, settings=settings)
    request: Any = SimpleNamespace(app=SimpleNamespace(state=state))
    desk = desktop_service(request)
    async with env.sessions() as db:
        user, pc = await db.get(User, env.user), await db.get(Device, env.device)
    assert user is not None
    assert pc is not None
    await presence.set_online(redis, keys, pc.id)
    how: dict[str, Any] = {"channel": "web", "reason": "mute it", "chat_id": None}
    asked = await desk.request(user, pc, Volume(op="mute"), **how)
    assert isinstance(asked, Asked)
    first = await desk.decide(env.user, asked.action.id, approve=True, always=True, via="web")
    again = await desk.decide(env.user, asked.action.id, approve=True, always=True, via="web")
    assert (first.status, again.status) == ("approved", "already")
    assert isinstance(await desk.request(user, pc, Volume(op="mute"), **how), Started)
    no = await desk.request(user, pc, Lock(), **how)
    assert isinstance(no, Asked)
    denied = await desk.decide(env.user, no.action.id, approve=False, always=False, via="web")
    assert denied.status == "denied"


async def test_deleting_the_user_takes_it_all(env: Env) -> None:
    await env.ask()
    async with env.sessions() as db, db.begin():
        await store.grant(db, env.user, env.device, Lock())
        await db.execute(text("DELETE FROM users WHERE id = :u"), {"u": env.user})
    async with env.sessions() as db:
        for table in ("devices", "desktop_actions", "desktop_grants"):
            count = await db.scalar(
                text(f"SELECT count(*) FROM {table} WHERE user_id = :u"),  # noqa: S608
                {"u": env.user},
            )
            assert count == 0, table
        assert await db.get(Device, env.device) is None
