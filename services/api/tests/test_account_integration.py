"""Export and delete one user on real Postgres + Redis. Runs in CI; skipped without the env."""

from __future__ import annotations

import io
import json
import os
import uuid
import zipfile
from collections.abc import AsyncIterator
from datetime import UTC, date, datetime, timedelta
from typing import Any, cast

import httpx
import pytest
from asgi_lifespan import LifespanManager
from pydantic import SecretStr
from sqlalchemy import func, select

from budbyte_api import repo
from budbyte_api.auth import sessions
from budbyte_api.db import make_engine, session_factory
from budbyte_api.main import create_app
from budbyte_api.models import (
    Activity,
    Base,
    Commitment,
    DesktopAction,
    DesktopGrant,
    Device,
    Episode,
    MagicLink,
    Memory,
    NudgeSettings,
    Profile,
    ProfileRevision,
    ProviderKey,
    UsageDaily,
    User,
)
from budbyte_api.redis_conn import close, redis_from_url
from budbyte_api.settings import Settings
from tests.test_graph import FakeGateway

DB_URL = os.environ.get("BUDBYTE_TEST_DATABASE_URL")
REDIS_URL = os.environ.get("BUDBYTE_TEST_REDIS_URL")
pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not (DB_URL and REDIS_URL), reason="integration env not configured"),
]
NOW = datetime.now(UTC)
WEB = "http://localhost:3000"
CHECKPOINTS = ("checkpoints", "checkpoint_blobs", "checkpoint_writes")


class World:
    def __init__(self, client: httpx.AsyncClient, factory: Any, settings: Settings) -> None:
        self.client, self.factory, self.settings = client, factory, settings

    async def person(self, word: str) -> tuple[uuid.UUID, dict[str, str], str]:
        """A user with a row in every table and a chat. Returns id, cookie and email."""
        email = f"{uuid.uuid4().hex}@example.com"
        async with self.factory() as db, db.begin():
            user = await repo.get_or_create_telegram_user(
                db, tg_id=uuid.uuid4().int % 10**12, username=None, first_name=word
            )
            me = user.id
            token = await sessions.create(
                db, self.settings, user_id=me, user_agent="test", ip="127.0.0.1"
            )
            await repo.link_identity(db, user_id=me, kind="email", subject=email, username=None)
            old = {"content_hash": uuid.uuid4().hex, "source_channel": "web", "kind": "fact"}
            pc = Device(user_id=me, name=f"{word} PC", public_key="PC-KEY", paired_at=NOW)
            db.add(pc)
            await db.flush()
            db.add_all(
                [
                    DesktopGrant(user_id=me, device_id=pc.id, kind="lock", target=""),
                    DesktopAction(
                        user_id=me, device_id=pc.id, kind="lock", args={}, summary=f"{word} lock",
                        detail="d", reason="r", tier=1, channel="web", requested_at=NOW,
                        expires_at=NOW,
                    ),
                    Memory(user_id=me, content=f"{word} fact", **old),
                    Commitment(
                        user_id=me, title=f"{word} to-do", source_channel="web", origin="manual",
                        dedupe_key="k", due_at=NOW, due_kind="datetime",
                    ),
                    Episode(
                        user_id=me, status="open", started_at=NOW, ended_at=NOW,
                        last_message_id="m", summary=f"{word} summary",
                    ),
                    Profile(user_id=me, markdown=f"{word} profile"),
                    ProfileRevision(
                        user_id=me, author="you", status="applied", before="", after="x"
                    ),
                    NudgeSettings(user_id=me),
                    Activity(user_id=me, kind="nudge", title="n", channel="web"),
                    ProviderKey(
                        user_id=me, provider="groq", ciphertext="SECRET-CIPHER", last4="9876"
                    ),
                    UsageDaily(user_id=me, day=date(2026, 1, 1), provider="p", model="m"),
                    MagicLink(
                        email=email, token_hash=uuid.uuid4().hex, expires_at=NOW + timedelta(1)
                    ),
                ]
            )  # fmt: skip
        cookie = {"Cookie": f"{sessions.COOKIE_NAME}={token}", "Origin": WEB}
        r = await self.client.post("/chat/messages", json={"text": f"{word} chat"}, headers=cookie)
        assert "event: done" in r.text
        return me, cookie, email

    async def left(self, me: uuid.UUID, email: str) -> dict[str, int]:
        """How many rows each table still holds for this user."""
        counts: dict[str, int] = {}
        async with self.factory() as db:
            for name, table in Base.metadata.tables.items():
                if name == "magic_links":
                    where = table.c.email == email
                else:
                    where = (table.c.id if name == "users" else table.c.user_id) == me
                counts[name] = (
                    await db.scalar(select(func.count()).select_from(table).where(where))
                ) or 0
            conn = await db.connection()
            for name in CHECKPOINTS:
                found = await conn.exec_driver_sql(
                    f"SELECT count(*) FROM {name} WHERE thread_id = $1",  # noqa: S608
                    (f"user:{me}",),
                )
                counts[name] = found.scalar_one()
        return counts


@pytest.fixture
async def w() -> AsyncIterator[World]:
    assert DB_URL
    assert REDIS_URL
    settings = Settings(
        environment="test",
        database_url=SecretStr(DB_URL),
        redis_url=SecretStr(REDIS_URL),
        session_secret=SecretStr("s" * 40),
        web_origin=WEB,
        run_migrations_on_startup=True,
        redis_key_prefix=f"it{uuid.uuid4().hex[:8]}:",
    )
    redis = redis_from_url(REDIS_URL)
    engine = make_engine(DB_URL)
    app = create_app(settings, redis=redis, engine=engine, gateway=cast(Any, FakeGateway()))
    factory = session_factory(engine)
    try:
        async with LifespanManager(app):
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                yield World(client, factory, settings)
    finally:
        async with factory() as db, db.begin():
            for user in await db.scalars(select(User).where(User.display_name.in_(["Ann", "Bo"]))):
                await db.delete(user)
        await engine.dispose()
        await close(redis)


async def test_export_and_delete_cover_every_table_of_one_user(w: World) -> None:
    ann, as_ann, ann_mail = await w.person("Ann")
    bo, as_bo, bo_mail = await w.person("Bo")
    before = await w.left(ann, ann_mail)
    assert min(before.values()) >= 1, before  # the test really covers every table

    r = await w.client.get("/me/export", headers=as_ann)
    assert r.status_code == 200
    with zipfile.ZipFile(io.BytesIO(r.content)) as z:
        everything = "\n".join(z.read(n).decode() for n in z.namelist())
        account = json.loads(z.read("settings.json"))
    for thing in ("fact", "to-do", "summary", "profile", "chat", "PC", "lock"):
        assert f"Ann {thing}" in everything
    assert "Bo " not in everything
    assert "SECRET-CIPHER" not in everything
    assert account["saved_ai_keys"][0]["provider"] == "groq"

    body = {"phrase": "delete my account"}
    gone = await w.client.post("/me/delete", json=body, headers=as_ann)
    assert gone.status_code == 204
    after = await w.left(ann, ann_mail)
    assert set(after.values()) == {0}, after
    assert (await w.client.get("/me", headers=as_ann)).status_code == 401
    assert min((await w.left(bo, bo_mail)).values()) >= 1
    assert (await w.client.get("/me", headers=as_bo)).status_code == 200
