"""Integration tests against real Postgres (pgvector) + Redis.

Run in CI via service containers. Locally: set BUDBYTE_TEST_DATABASE_URL and
BUDBYTE_TEST_REDIS_URL (e.g. from `docker compose -f infra/compose.yml up db redis`).
"""

from __future__ import annotations

import asyncio
import os
import uuid
from typing import Any, cast

import httpx
import pytest
from alembic import command
from asgi_lifespan import LifespanManager
from pydantic import SecretStr
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.engine import Connection
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine

from budbyte_api.db import db_now, make_engine
from budbyte_api.db_types import from_literal, to_literal
from budbyte_api.main import create_app
from budbyte_api.migrate import alembic_config, run_migrations
from budbyte_api.queue import Consumer, Lane, enqueue, reap
from budbyte_api.redis_conn import close, redis_from_url
from budbyte_api.redis_keys import RedisKeys
from budbyte_api.settings import Settings

DB_URL = os.environ.get("BUDBYTE_TEST_DATABASE_URL")
REDIS_URL = os.environ.get("BUDBYTE_TEST_REDIS_URL")

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not (DB_URL and REDIS_URL), reason="integration env not configured"),
]


async def test_migrations_apply_and_are_safe_to_run_concurrently() -> None:
    assert DB_URL
    await asyncio.gather(*(run_migrations(DB_URL) for _ in range(3)))
    engine = make_engine(DB_URL)
    try:
        async with engine.connect() as conn:
            exts = set(
                (await conn.execute(text("SELECT extname FROM pg_extension"))).scalars().all()
            )
            version = (
                await conn.execute(text("SELECT version_num FROM alembic_version"))
            ).scalar_one()
        assert {"vector", "pgcrypto"} <= exts
        assert version == "0003"
        assert (await db_now(engine)).tzinfo is not None
    finally:
        await engine.dispose()


async def test_readyz_is_ok_with_real_dependencies() -> None:
    assert DB_URL
    assert REDIS_URL
    settings = Settings(
        environment="test",
        database_url=SecretStr(DB_URL),
        redis_url=SecretStr(REDIS_URL),
        run_migrations_on_startup=True,
    )
    app = create_app(settings)
    async with LifespanManager(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
            r = await c.get("/readyz")
    assert r.status_code == 200, r.text
    assert r.json()["checks"] == {"database": "ok", "redis": "ok"}


def _random_keys() -> RedisKeys:
    return RedisKeys(f"it{uuid.uuid4().hex[:8]}:")


async def _cleanup(r: Redis, keys: RedisKeys) -> None:
    found: list[str] = await cast(Any, r).keys(f"{keys.prefix}*")
    if found:
        await r.delete(*found)


async def test_real_redis_queue_roundtrip() -> None:
    assert REDIS_URL
    r = redis_from_url(REDIS_URL)
    keys = _random_keys()
    try:
        await enqueue(r, keys, Lane.INGEST, {"type": "b"})
        await enqueue(r, keys, Lane.INTERACTIVE, {"type": "a"})
        c = Consumer(r, keys, "w1")
        first = await c.next(1)
        second = await c.next(1)
        assert first is not None
        assert second is not None
        assert first.job == {"type": "a"}
        assert second.job == {"type": "b"}
        assert await c.next(1) is None
    finally:
        await _cleanup(r, keys)
        await close(r)


async def test_real_redis_crashed_workers_job_is_redelivered() -> None:
    assert REDIS_URL
    r = redis_from_url(REDIS_URL)
    keys = _random_keys()
    now = [1_000.0]
    try:
        crashed = Consumer(r, keys, "crashed", now=lambda: now[0])
        await crashed.heartbeat()
        await enqueue(r, keys, Lane.NUDGE, {"type": "important"})
        assert await crashed.next(1) is not None  # claimed, never acked: the worker "dies"
        assert await r.llen(keys.queue("nudge")) == 0

        now[0] += 91
        assert await reap(r, keys, now=lambda: now[0]) == 1

        survivor = Consumer(r, keys, "survivor", now=lambda: now[0])
        got = await survivor.next(1)
        assert got is not None
        # The reaper counts redeliveries so a job that keeps killing workers is dropped (ticket 01).
        assert got.job == {"type": "important", "_redeliveries": 1}
        assert got.lane is Lane.NUDGE
        await survivor.ack(got)
        assert await r.llen(keys.processing("survivor")) == 0
    finally:
        await _cleanup(r, keys)
        await close(r)


async def test_real_redis_rate_limiter_sets_ttl_once_per_window() -> None:
    # Fakeredis is not Redis: prove the MULTI pipeline + TTL repair on the real server.
    from budbyte_api.routes.telegram import (
        CHAT_RATE_LIMIT_PER_MINUTE,
        _within_rate_limit,  # pyright: ignore[reportPrivateUsage]
    )

    assert REDIS_URL
    r = redis_from_url(REDIS_URL)
    keys = _random_keys()
    key = keys.tg_chat_rate(-999)
    try:
        results = [
            await _within_rate_limit(r, keys, -999) for _ in range(CHAT_RATE_LIMIT_PER_MINUTE + 1)
        ]
        assert results == [True] * CHAT_RATE_LIMIT_PER_MINUTE + [False]
        assert 0 < await r.ttl(key) <= 60
    finally:
        await _cleanup(r, keys)
        await close(r)


async def _public_tables(engine: AsyncEngine) -> set[str]:
    async with engine.connect() as conn:
        rows = await conn.execute(
            text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
        )
        return set(rows.scalars().all())


def _alembic(conn: Connection, action: str, rev: str) -> None:
    cfg = alembic_config()
    cfg.attributes["connection"] = conn
    (command.downgrade if action == "down" else command.upgrade)(cfg, rev)


async def test_migration_0002_upgrade_downgrade_upgrade() -> None:
    assert DB_URL
    new_tables = {"users", "identities", "sessions", "magic_links", "provider_keys", "usage_daily"}
    await run_migrations(DB_URL)
    engine = make_engine(DB_URL)
    try:
        assert new_tables <= await _public_tables(engine)
        async with engine.connect() as conn, conn.begin():
            await conn.run_sync(_alembic, "down", "0001")
        assert not new_tables & await _public_tables(engine)
        async with engine.connect() as conn, conn.begin():
            await conn.run_sync(_alembic, "up", "head")
        assert new_tables <= await _public_tables(engine)
    finally:
        await engine.dispose()


async def test_migration_0003_upgrade_downgrade_upgrade() -> None:
    assert DB_URL
    new_tables = {"memories", "profiles", "profile_revisions", "episodes"}
    await run_migrations(DB_URL)
    engine = make_engine(DB_URL)
    try:
        assert new_tables <= await _public_tables(engine)
        async with engine.connect() as conn, conn.begin():
            await conn.run_sync(_alembic, "down", "0002")
        assert not new_tables & await _public_tables(engine)
        async with engine.connect() as conn:
            exts = set(
                (await conn.execute(text("SELECT extname FROM pg_extension"))).scalars().all()
            )
        assert "vector" in exts  # downgrade leaves the extension in place
        async with engine.connect() as conn, conn.begin():
            await conn.run_sync(_alembic, "up", "head")
        assert new_tables <= await _public_tables(engine)
    finally:
        await engine.dispose()


async def test_memory_vector_roundtrip_tsv_and_unique_indexes() -> None:
    assert DB_URL
    await run_migrations(DB_URL)
    engine = make_engine(DB_URL)
    uid = uuid.uuid4()
    vec = [0.25] * 384
    try:
        async with engine.begin() as conn:
            await conn.execute(
                text("INSERT INTO users (id, display_name) VALUES (:u, 'mem-test')"), {"u": uid}
            )
            await conn.execute(
                text(
                    "INSERT INTO memories (user_id, kind, content, content_hash, source_channel,"
                    " embedding) VALUES (:u, 'fact', 'Mum likes jasmine tea', 'h1', 'web',"
                    " CAST(:e AS vector))"
                ),
                {"u": uid, "e": to_literal(vec)},
            )
            row = (
                await conn.execute(
                    text(
                        "SELECT embedding::text, tsv @@ to_tsquery('english', 'jasmine') AS hit"
                        " FROM memories WHERE user_id = :u"
                    ),
                    {"u": uid},
                )
            ).one()
            assert from_literal(row[0]) == vec
            assert row[1] is True

        # A second active memory with the same hash is rejected; a superseded one is not.
        async with engine.connect() as conn:
            with pytest.raises(IntegrityError):
                await conn.execute(
                    text(
                        "INSERT INTO memories (user_id, kind, content, content_hash,"
                        " source_channel) VALUES (:u, 'fact', 'x', 'h1', 'web')"
                    ),
                    {"u": uid},
                )

        ep = (
            "INSERT INTO episodes (user_id, status, started_at, ended_at, last_message_id)"
            " VALUES (:u, :s, now(), now(), 'm1')"
        )
        async with engine.begin() as conn:
            await conn.execute(text(ep), {"u": uid, "s": "open"})
            await conn.execute(text(ep), {"u": uid, "s": "closed"})
        async with engine.connect() as conn:
            with pytest.raises(IntegrityError):
                await conn.execute(text(ep), {"u": uid, "s": "open"})

        rev = (
            "INSERT INTO profile_revisions (user_id, author, status, before, after)"
            " VALUES (:u, 'budbyte', :s, 'a', 'b')"
        )
        async with engine.begin() as conn:
            await conn.execute(text(rev), {"u": uid, "s": "proposed"})
            await conn.execute(text(rev), {"u": uid, "s": "applied"})
        async with engine.connect() as conn:
            with pytest.raises(IntegrityError):
                await conn.execute(text(rev), {"u": uid, "s": "proposed"})
    finally:
        async with engine.begin() as conn:
            await conn.execute(text("DELETE FROM users WHERE id = :u"), {"u": uid})
        await engine.dispose()
