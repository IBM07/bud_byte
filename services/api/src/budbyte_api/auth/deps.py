"""Auth dependencies: ``current_user`` (401 without a valid session) and ``optional_user``."""

from __future__ import annotations

from datetime import timedelta
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from budbyte_api import repo
from budbyte_api.auth import sessions
from budbyte_api.deps import get_db
from budbyte_api.models import User
from budbyte_api.settings import Settings

# last_seen_at is refreshed at most this often, to save writes.
TOUCH_INTERVAL = timedelta(minutes=5)


async def optional_user(
    request: Request, db: Annotated[AsyncSession, Depends(get_db)]
) -> User | None:
    token = request.cookies.get(sessions.COOKIE_NAME)
    if not token:
        return None
    settings: Settings = request.app.state.settings
    found = await sessions.resolve(db, settings, token)
    if found is None:
        return None
    row, user = found
    now = sessions.utcnow()
    if now - row.last_seen_at >= TOUCH_INTERVAL:
        await repo.touch_session(db, row.token_hash, now)
    return user


async def current_user(user: Annotated[User | None, Depends(optional_user)]) -> User:
    if user is None:
        raise HTTPException(status_code=401, detail="not signed in")
    return user
