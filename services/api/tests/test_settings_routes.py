from __future__ import annotations

from collections.abc import AsyncIterator
from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

import fakeredis
import httpx
import pytest
import structlog
from asgi_lifespan import LifespanManager
from cryptography.fernet import Fernet
from fastapi import FastAPI
from pydantic import SecretStr

from budbyte_api import repo
from budbyte_api.auth.deps import current_user
from budbyte_api.deps import get_db
from budbyte_api.llm.byok import decrypt_key
from budbyte_api.llm.chains import load_chains
from budbyte_api.llm.factory import build_gateway
from budbyte_api.llm.providers import ProviderError
from budbyte_api.logging import configure_logging
from budbyte_api.main import create_app
from budbyte_api.redis_keys import RedisKeys
from budbyte_api.settings import Settings

USER_ID = uuid4()
SUBMITTED = "gsk-SUPER-SECRET-submitted-9876"


def make_settings() -> Settings:
    return Settings(
        environment="test",
        database_url=None,
        sentry_dsn=None,
        run_migrations_on_startup=False,
        redis_url=SecretStr("redis://unused:6379/0"),
        encryption_key=SecretStr(Fernet.generate_key().decode()),
        groq_api_key=SecretStr("shared-groq"),
    )


class Store:
    """In-memory stand-in for the provider_keys repo functions."""

    def __init__(self) -> None:
        self.rows: dict[str, Any] = {}

    def install(self, monkeypatch: pytest.MonkeyPatch) -> None:
        async def upsert(
            db: Any, *, user_id: UUID, provider: str, ciphertext: str, last4: str
        ) -> Any:
            self.rows[provider] = SimpleNamespace(
                provider=provider, ciphertext=ciphertext, last4=last4
            )

        async def list_(db: Any, user_id: UUID) -> list[Any]:
            return list(self.rows.values())

        async def delete(db: Any, *, user_id: UUID, provider: str) -> bool:
            return self.rows.pop(provider, None) is not None

        monkeypatch.setattr(repo, "upsert_provider_key", upsert)
        monkeypatch.setattr(repo, "list_provider_keys", list_)
        monkeypatch.setattr(repo, "delete_provider_key", delete)


class Ctx:
    def __init__(self, client: httpx.AsyncClient, app: FastAPI, store: Store, settings: Settings):
        self.client, self.app, self.store, self.settings = client, app, store, settings
        self.valid: bool | str = True
        self.validated: list[tuple[str, str]] = []


@pytest.fixture
async def ctx(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[Ctx]:
    settings = make_settings()
    redis = fakeredis.FakeAsyncRedis(decode_responses=True)
    gateway = build_gateway(settings, redis, RedisKeys("t:"), None, chains=load_chains())  # type: ignore[arg-type]
    store = Store()
    store.install(monkeypatch)
    app = create_app(settings, redis=redis, gateway=gateway)

    async def fake_db() -> AsyncIterator[object]:
        yield object()

    async def fake_user() -> Any:
        return SimpleNamespace(id=USER_ID)

    app.dependency_overrides[get_db] = fake_db
    app.dependency_overrides[current_user] = fake_user
    holder: dict[str, Ctx] = {}

    async def validate(provider: str, api_key: str) -> bool:
        c = holder["c"]
        c.validated.append((provider, api_key))
        if c.valid == "boom":
            raise ProviderError("down")
        return bool(c.valid)

    monkeypatch.setattr(gateway, "validate_key", validate)
    async with LifespanManager(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            holder["c"] = Ctx(client, app, store, settings)
            yield holder["c"]


async def test_list_providers_never_returns_keys(ctx: Ctx) -> None:
    r = await ctx.client.get("/settings/providers")
    assert r.status_code == 200
    by_id = {p["id"]: p for p in r.json()}
    assert by_id["groq"]["shared_available"] is True
    assert by_id["groq"]["byok"] is None
    assert by_id["gemini"]["shared_available"] is False
    assert {"id", "label", "shared_available", "byok"} == set(by_id["groq"])


async def test_put_valid_key_stores_encrypted(ctx: Ctx) -> None:
    r = await ctx.client.put("/settings/providers/groq", json={"api_key": SUBMITTED})
    assert r.status_code == 204
    assert ctx.validated == [("groq", SUBMITTED)]
    row = ctx.store.rows["groq"]
    assert row.last4 == "9876"
    assert SUBMITTED not in row.ciphertext
    assert decrypt_key(ctx.settings, row.ciphertext) == SUBMITTED
    listed = {p["id"]: p for p in (await ctx.client.get("/settings/providers")).json()}
    assert listed["groq"]["byok"] == {"last4": "9876"}
    assert SUBMITTED not in (await ctx.client.get("/settings/providers")).text


async def test_put_invalid_key_is_422(ctx: Ctx) -> None:
    ctx.valid = False
    r = await ctx.client.put("/settings/providers/groq", json={"api_key": SUBMITTED})
    assert r.status_code == 422
    assert r.json() == {"error": "invalid_key"}
    assert ctx.store.rows == {}


async def test_put_validation_outage_is_502(ctx: Ctx) -> None:
    ctx.valid = "boom"
    r = await ctx.client.put("/settings/providers/groq", json={"api_key": SUBMITTED})
    assert r.status_code == 502
    assert ctx.store.rows == {}


async def test_unknown_provider_404(ctx: Ctx) -> None:
    put = await ctx.client.put("/settings/providers/nope", json={"api_key": SUBMITTED})
    assert put.status_code == 404
    assert (await ctx.client.delete("/settings/providers/nope")).status_code == 404


async def test_delete(ctx: Ctx) -> None:
    await ctx.client.put("/settings/providers/groq", json={"api_key": SUBMITTED})
    assert (await ctx.client.delete("/settings/providers/groq")).status_code == 204
    assert ctx.store.rows == {}


async def test_usage_today(ctx: Ctx) -> None:
    r = await ctx.client.get("/usage/today")
    assert r.status_code == 200
    assert r.json() == {"tier": "full", "credits_used": 0, "credits_limit": 150, "byok": False}
    await ctx.client.put("/settings/providers/groq", json={"api_key": SUBMITTED})
    assert (await ctx.client.get("/usage/today")).json()["byok"] is True


async def test_unauthenticated_is_401(ctx: Ctx) -> None:
    del ctx.app.dependency_overrides[current_user]
    for method, path in [
        ("GET", "/settings/providers"),
        ("PUT", "/settings/providers/groq"),
        ("DELETE", "/settings/providers/groq"),
        ("GET", "/usage/today"),
    ]:
        r = await ctx.client.request(
            method, path, json={"api_key": SUBMITTED} if method == "PUT" else None
        )
        assert r.status_code == 401, path


async def test_put_without_encryption_key_is_503(ctx: Ctx) -> None:
    ctx.app.state.settings = Settings(environment="test", sentry_dsn=None)
    r = await ctx.client.put("/settings/providers/groq", json={"api_key": SUBMITTED})
    assert r.status_code == 503


async def test_submitted_key_never_logged(ctx: Ctx, capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging("DEBUG", json=True)
    with structlog.testing.capture_logs() as captured:
        await ctx.client.put("/settings/providers/groq", json={"api_key": SUBMITTED})
        ctx.valid = False
        await ctx.client.put("/settings/providers/groq", json={"api_key": SUBMITTED})
    out = capsys.readouterr()
    assert SUBMITTED not in repr(captured)
    assert SUBMITTED not in out.out + out.err


async def test_cloudflare_is_not_offered_for_own_keys(ctx: Ctx) -> None:
    listed = [p["id"] for p in (await ctx.client.get("/settings/providers")).json()]
    assert "groq" in listed
    assert "cloudflare" not in listed


async def test_saving_keys_is_rate_limited(ctx: Ctx) -> None:
    codes = [
        (await ctx.client.put("/settings/providers/groq", json={"api_key": SUBMITTED})).status_code
        for _ in range(21)
    ]
    assert codes == [204] * 20 + [429]
    assert len(ctx.validated) == 20
