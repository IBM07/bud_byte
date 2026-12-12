from __future__ import annotations

import os
import uuid
from collections.abc import AsyncIterator
from typing import Any, cast

import fakeredis
import httpx
import pytest
from asgi_lifespan import LifespanManager
from pydantic import SecretStr

from budbyte_api.main import create_app
from budbyte_api.redis_keys import RedisKeys
from budbyte_api.settings import Settings

# Tests must never pick up the developer's real .env (DB URLs, Sentry DSN, bot tokens).
Settings.model_config["env_file"] = None

PATH_SECRET = "path-secret-123"
HEADER_SECRET = "header-secret-456"


@pytest.fixture(autouse=True)
def _isolate_app_env(monkeypatch: pytest.MonkeyPatch) -> None:  # pyright: ignore[reportUnusedFunction]
    """Hide exported BUDBYTE_* app settings from tests, as env_file=None does for .env.

    BUDBYTE_TEST_* stay: they are the integration-test database/Redis URLs, not app settings.
    """
    for name in list(os.environ):
        if name.startswith("BUDBYTE_") and not name.startswith("BUDBYTE_TEST_"):
            monkeypatch.delenv(name)


@pytest.fixture
def settings() -> Settings:
    return Settings(
        environment="test",
        database_url=None,
        redis_url=SecretStr("redis://unused:6379/0"),
        telegram_bot_token=SecretStr("123:abc"),
        telegram_webhook_secret=SecretStr(HEADER_SECRET),
        telegram_path_secret=SecretStr(PATH_SECRET),
        sentry_dsn=None,  # the client fixture must never initialise a real Sentry client
        run_migrations_on_startup=False,
        redis_key_prefix=f"t{uuid.uuid4().hex[:8]}:",
    )


@pytest.fixture
def keys(settings: Settings) -> RedisKeys:
    return RedisKeys(settings.redis_key_prefix)


@pytest.fixture
def fake_redis() -> fakeredis.FakeAsyncRedis:
    return fakeredis.FakeAsyncRedis(decode_responses=True)


@pytest.fixture
async def client(
    settings: Settings, fake_redis: fakeredis.FakeAsyncRedis
) -> AsyncIterator[httpx.AsyncClient]:
    app = create_app(settings, redis=fake_redis)
    async with LifespanManager(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
            yield c


def tg_update(update_id: int = 1, text: str = "hi", chat_id: int = 42) -> dict[str, Any]:
    return {
        "update_id": update_id,
        "message": {
            "message_id": 10,
            "date": 1_700_000_000,
            "chat": {"id": chat_id, "type": "private"},
            "from": {"id": chat_id, "is_bot": False, "first_name": "T"},
            "text": text,
        },
    }


async def stored_keys(r: fakeredis.FakeAsyncRedis, pattern: str = "*") -> list[str]:
    """Every key matching ``pattern`` (typed: redis-py's scan stubs are partly unknown)."""
    found: list[str] = await cast(Any, r).keys(pattern)
    return found
