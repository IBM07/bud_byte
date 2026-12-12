"""A full chat turn against real Postgres (checkpointer) + Redis (turn lock)."""

from __future__ import annotations

import os
import uuid
from collections.abc import AsyncIterator
from typing import Any, cast

import httpx
import pytest
from asgi_lifespan import LifespanManager
from pydantic import SecretStr

from budbyte_api import repo
from budbyte_api.auth.deps import current_user
from budbyte_api.db import make_engine, session_factory
from budbyte_api.main import create_app
from budbyte_api.models import User
from budbyte_api.redis_conn import close, redis_from_url
from budbyte_api.settings import Settings

from .test_graph import FakeGateway

DB_URL = os.environ.get("BUDBYTE_TEST_DATABASE_URL")
REDIS_URL = os.environ.get("BUDBYTE_TEST_REDIS_URL")

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not (DB_URL and REDIS_URL), reason="integration env not configured"),
]


@pytest.fixture
async def real_app() -> AsyncIterator[tuple[httpx.AsyncClient, User]]:
    assert DB_URL
    assert REDIS_URL
    settings = Settings(
        environment="test",
        database_url=SecretStr(DB_URL),
        redis_url=SecretStr(REDIS_URL),
        run_migrations_on_startup=True,
        redis_key_prefix=f"it{uuid.uuid4().hex[:8]}:",
    )
    redis = redis_from_url(REDIS_URL)
    engine = make_engine(DB_URL)
    gw = FakeGateway()
    gw.replies = [["Hello ", "friend"]]
    app = create_app(settings, redis=redis, engine=engine, gateway=cast(Any, gw))
    try:
        async with LifespanManager(app):
            async with session_factory(engine)() as db, db.begin():
                user = await repo.get_or_create_telegram_user(
                    db,
                    tg_id=int(uuid.uuid4().int % 10**12),
                    username=None,
                    first_name="It",
                )
                db.expunge(user)
            app.dependency_overrides[current_user] = lambda: user
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
                yield c, user
    finally:
        await engine.dispose()
        await close(redis)


async def test_a_turn_is_persisted_and_listed(real_app: tuple[httpx.AsyncClient, User]) -> None:
    client, _user = real_app
    r = await client.post("/chat/messages", json={"text": "hi buddy"})
    assert r.status_code == 200
    assert "event: done" in r.text
    assert "Hello " in r.text

    listed = await client.get("/chat/messages")
    assert listed.status_code == 200
    messages = listed.json()["messages"]
    assert [(m["role"], m["text"], m["channel"]) for m in messages] == [
        ("user", "hi buddy", "web"),
        ("buddy", "Hello friend", "web"),
    ]
