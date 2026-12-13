"""Repository behaviour against real Postgres. Skipped unless BUDBYTE_TEST_DATABASE_URL is set."""

from __future__ import annotations

import asyncio
import os
import random
from collections.abc import AsyncIterator
from datetime import UTC, date, datetime, timedelta
from uuid import UUID

import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from budbyte_api import repo
from budbyte_api.db import make_engine, session_factory
from budbyte_api.migrate import run_migrations
from budbyte_api.models import Identity, UsageDaily

DB_URL = os.environ.get("BUDBYTE_TEST_DATABASE_URL")

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not DB_URL, reason="BUDBYTE_TEST_DATABASE_URL not configured"),
]

NOW = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)

Factory = async_sessionmaker[AsyncSession]


def _rand() -> int:
    return random.randint(10**9, 10**15)  # noqa: S311


@pytest.fixture
async def engine() -> AsyncIterator[AsyncEngine]:
    assert DB_URL
    await run_migrations(DB_URL)
    eng = make_engine(DB_URL)
    try:
        yield eng
    finally:
        await eng.dispose()


@pytest.fixture
def factory(engine: AsyncEngine) -> Factory:
    return session_factory(engine)


async def _new_user(factory: Factory) -> UUID:
    async with factory() as db:
        user = await repo.get_or_create_telegram_user(
            db, tg_id=_rand(), username="u", first_name="U"
        )
        await db.commit()
        return user.id


async def test_get_or_create_is_idempotent(factory: Factory) -> None:
    tg = _rand()
    async with factory() as db:
        a = await repo.get_or_create_telegram_user(db, tg_id=tg, username="ann", first_name="Ann")
        await db.commit()
    async with factory() as db:
        b = await repo.get_or_create_telegram_user(db, tg_id=tg, username="ann", first_name="Ann")
        await db.commit()
        assert b.id == a.id
        assert a.display_name == "Ann"
        assert a.is_admin is False
        idents = await repo.list_identities(db, a.id)
        assert [(i.kind, i.subject, i.username) for i in idents] == [("telegram", str(tg), "ann")]


async def test_user_by_telegram_is_lookup_only(factory: Factory) -> None:
    tg_id = _rand()
    async with factory() as db:
        assert await repo.user_by_telegram(db, tg_id) is None
        assert await repo.user_by_telegram(db, tg_id) is None  # still nothing was created
        made = await repo.get_or_create_telegram_user(
            db, tg_id=tg_id, username=None, first_name="Ann"
        )
        found = await repo.user_by_telegram(db, tg_id)
        assert found is not None
        assert found.id == made.id
        await db.rollback()


async def test_get_or_create_concurrent_calls_make_one_user(factory: Factory) -> None:
    tg = _rand()

    async def one() -> UUID:
        async with factory() as db:
            user = await repo.get_or_create_telegram_user(
                db, tg_id=tg, username="x", first_name="X"
            )
            await db.commit()
            return user.id

    ids = await asyncio.wait_for(asyncio.gather(*(one() for _ in range(8))), 20)
    assert len(set(ids)) == 1
    async with factory() as db:
        rows = (await db.execute(select(Identity).where(Identity.subject == str(tg)))).scalars()
        assert len(rows.all()) == 1
        orphans = (
            await db.execute(
                text(
                    "SELECT count(*) FROM users u WHERE NOT EXISTS "
                    "(SELECT 1 FROM identities i WHERE i.user_id = u.id)"
                )
            )
        ).scalar_one()
        assert orphans == 0


async def test_get_or_create_admin_flag(factory: Factory) -> None:
    async with factory() as db:
        u = await repo.get_or_create_telegram_user(
            db, tg_id=_rand(), username=None, first_name=None, is_admin=True
        )
        await db.commit()
        assert u.is_admin is True
        assert u.display_name.startswith("Telegram ")


async def test_link_identity_idempotent_and_conflict(factory: Factory) -> None:
    a = await _new_user(factory)
    b = await _new_user(factory)
    email = f"{_rand()}@example.com"
    async with factory() as db:
        first = await repo.link_identity(db, user_id=a, kind="email", subject=email, username=None)
        again = await repo.link_identity(db, user_id=a, kind="email", subject=email, username=None)
        assert first.id == again.id
        await db.commit()
    async with factory() as db:
        with pytest.raises(repo.IdentityConflict):
            await repo.link_identity(db, user_id=b, kind="email", subject=email, username=None)
        await db.rollback()
    async with factory() as db:
        assert {i.kind for i in await repo.list_identities(db, a)} == {"telegram", "email"}
        assert {i.kind for i in await repo.list_identities(db, b)} == {"telegram"}


async def test_session_expiry_and_revoke(factory: Factory) -> None:
    uid = await _new_user(factory)
    token = f"h-{_rand()}"
    async with factory() as db:
        s = await repo.create_session(
            db,
            user_id=uid,
            token_hash=token,
            expires_at=NOW + timedelta(days=1),
            user_agent="ua",
            ip="1.2.3.4",
        )
        await db.commit()
        assert s.token_hash == token
    async with factory() as db:
        found = await repo.get_active_session(db, token, NOW)
        assert found is not None
        session, user = found
        assert session.user_id == uid
        assert user.id == uid
        assert await repo.get_active_session(db, token, NOW + timedelta(days=1)) is None
        assert await repo.get_active_session(db, token, NOW + timedelta(days=2)) is None
        assert await repo.get_active_session(db, "missing", NOW) is None
        await repo.touch_session(db, token, NOW)
        found = await repo.get_active_session(db, token, NOW)
        assert found is not None
        assert found[0].last_seen_at == NOW
        await repo.revoke_session(db, token)
        assert await repo.get_active_session(db, token, NOW) is None
        await db.commit()


async def test_provider_keys_upsert_list_delete_scoped_by_user(factory: Factory) -> None:
    a = await _new_user(factory)
    b = await _new_user(factory)
    async with factory() as db:
        k1 = await repo.upsert_provider_key(
            db, user_id=a, provider="groq", ciphertext="c1", last4="1111"
        )
        k2 = await repo.upsert_provider_key(
            db, user_id=a, provider="groq", ciphertext="c2", last4="2222"
        )
        assert k1.id == k2.id
        assert k2.ciphertext == "c2"
        assert k2.last4 == "2222"
        await repo.upsert_provider_key(
            db, user_id=b, provider="groq", ciphertext="cb", last4="9999"
        )
        await db.commit()
    async with factory() as db:
        assert [(k.provider, k.last4) for k in await repo.list_provider_keys(db, a)] == [
            ("groq", "2222")
        ]
        assert [k.last4 for k in await repo.list_provider_keys(db, b)] == ["9999"]
        # A user cannot delete a key they do not have (nor someone else's).
        assert await repo.delete_provider_key(db, user_id=a, provider="gemini") is False
        assert await repo.delete_provider_key(db, user_id=a, provider="groq") is True
        assert await repo.list_provider_keys(db, a) == []
        assert [k.last4 for k in await repo.list_provider_keys(db, b)] == ["9999"]
        await db.commit()


async def test_add_usage_upsert_increments(factory: Factory) -> None:
    uid = await _new_user(factory)
    day = date(2026, 1, 1)
    async with factory() as db:
        for p, c in ((10, 5), (20, 7)):
            await repo.add_usage(
                db,
                user_id=uid,
                day=day,
                provider="groq",
                model="m",
                prompt_tokens=p,
                completion_tokens=c,
            )
        await repo.add_usage(
            db,
            user_id=uid,
            day=day,
            provider="groq",
            model="other",
            prompt_tokens=1,
            completion_tokens=1,
        )
        await db.commit()
    async with factory() as db:
        rows = (await db.execute(select(UsageDaily).where(UsageDaily.user_id == uid))).scalars()
        by_model = {r.model: (r.calls, r.prompt_tokens, r.completion_tokens) for r in rows}
        assert by_model == {"m": (2, 30, 12), "other": (1, 1, 1)}


async def test_deleting_a_user_cascades(factory: Factory) -> None:
    uid = await _new_user(factory)
    async with factory() as db:
        await repo.create_session(
            db, user_id=uid, token_hash=f"c-{uid}", expires_at=NOW, user_agent=None, ip=None
        )
        await repo.upsert_provider_key(db, user_id=uid, provider="p", ciphertext="c", last4="1")
        await repo.add_usage(
            db,
            user_id=uid,
            day=NOW.date(),
            provider="p",
            model="m",
            prompt_tokens=1,
            completion_tokens=1,
        )
        await db.commit()
    async with factory() as db:
        await db.execute(text("DELETE FROM users WHERE id = :i"), {"i": uid})
        await db.commit()
    async with factory() as db:
        for table in ("identities", "sessions", "provider_keys", "usage_daily"):
            n = (
                await db.execute(
                    text(f"SELECT count(*) FROM {table} WHERE user_id = :i"),  # noqa: S608
                    {"i": uid},
                )
            ).scalar_one()
            assert n == 0, table
        assert await repo.get_user(db, uid) is None
