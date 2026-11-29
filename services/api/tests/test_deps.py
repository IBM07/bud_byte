from __future__ import annotations

from typing import Annotated

import fakeredis
import httpx
from asgi_lifespan import LifespanManager
from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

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
