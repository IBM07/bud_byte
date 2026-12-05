from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Annotated

import fakeredis
import httpx
import pytest
from asgi_lifespan import LifespanManager
from fastapi import Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from budbyte_api import deps
from budbyte_api.deps import get_db
from budbyte_api.main import create_app
from budbyte_api.settings import Settings


async def test_get_db_returns_503_without_database(
    settings: Settings, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    app = create_app(settings, redis=fake_redis)

    @app.get("/_probe")
    async def probe(_db: Annotated[AsyncSession, Depends(get_db)]) -> dict[str, bool]:  # pyright: ignore[reportUnusedFunction]
        return {"ok": True}

    async with LifespanManager(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
            r = await c.get("/_probe")
    assert r.status_code == 503


async def test_changes_are_committed_before_the_response_is_sent(
    settings: Settings, fake_redis: fakeredis.FakeAsyncRedis, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A streamed reply must not hold the transaction, and a 204 must mean "saved"."""
    order: list[str] = []

    class Session:
        async def __aenter__(self) -> Session:
            return self

        async def __aexit__(self, *_a: object) -> None:
            order.append("closed")

        async def commit(self) -> None:
            order.append("committed")

        async def rollback(self) -> None:
            order.append("rolled back")

    def factory(_engine: object) -> type[Session]:
        return Session

    monkeypatch.setattr(deps, "session_factory", factory)
    app = create_app(settings, redis=fake_redis)

    async def body() -> AsyncIterator[str]:
        order.append("streaming")
        yield "x"

    @app.get("/_stream")
    async def probe(_db: deps.Db) -> StreamingResponse:  # pyright: ignore[reportUnusedFunction]
        return StreamingResponse(body())

    async with LifespanManager(app):
        app.state.engine = object()
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
            assert (await c.get("/_stream")).status_code == 200
        app.state.engine = None
    assert order == ["committed", "closed", "streaming"]
