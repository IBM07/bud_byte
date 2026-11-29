"""Auth API: Telegram deep-link sign-in, account linking, /me, logout."""

from __future__ import annotations

from datetime import timedelta
from typing import Annotated, Any, Literal
from uuid import UUID

import structlog
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from budbyte_api import repo
from budbyte_api.auth import codes, sessions
from budbyte_api.auth.deps import current_user, optional_user
from budbyte_api.auth.net import client_ip
from budbyte_api.deps import get_db
from budbyte_api.models import User
from budbyte_api.redis_keys import RedisKeys
from budbyte_api.settings import Settings

router = APIRouter(tags=["auth"])
log = structlog.get_logger()

START_LIMIT = 10
STATUS_LIMIT = 500  # 1.5 s polling over a 10-min code needs ~400
RATE_WINDOW_SECONDS = 600


class StartRequest(BaseModel):
    link: bool = False


class StartResponse(BaseModel):
    code: str
    deep_link: str
    expires_at: str


class IdentityOut(BaseModel):
    kind: str
    username: str | None


class Me(BaseModel):
    id: str
    display_name: str
    timezone: str
    is_admin: bool
    identities: list[IdentityOut]


class StatusResponse(BaseModel):
    status: Literal["pending", "done", "expired", "conflict"]
    user: Me | None = None


async def _build_me(db: AsyncSession, user: User) -> Me:
    identities = await repo.list_identities(db, user.id)
    return Me(
        id=str(user.id),
        display_name=user.display_name,
        timezone=user.timezone,
        is_admin=user.is_admin,
        identities=[IdentityOut(kind=i.kind, username=i.username) for i in identities],
    )


async def _check_rate(request: Request, scope: str, limit: int) -> None:
    settings: Settings = request.app.state.settings
    keys: RedisKeys = request.app.state.keys
    redis: Any = request.app.state.redis
    key = keys.auth_rate(scope, client_ip(request, settings))
    async with redis.pipeline(transaction=True) as pipe:
        pipe.set(key, 0, ex=RATE_WINDOW_SECONDS, nx=True)
        pipe.incr(key)
        _, count = await pipe.execute()
    if int(count) > limit:
        log.warning("auth.rate_limited", scope=scope)
        raise HTTPException(status_code=429, detail="too many requests")


@router.post("/auth/telegram/start", response_model=StartResponse)
async def telegram_start(
    request: Request,
    user: Annotated[User | None, Depends(optional_user)],
    body: StartRequest | None = None,
) -> StartResponse:
    settings: Settings = request.app.state.settings
    keys: RedisKeys = request.app.state.keys
    if not settings.telegram_bot_username:
        raise HTTPException(status_code=503, detail="telegram sign-in is not configured")
    await _check_rate(request, "start", START_LIMIT)
    link = body.link if body else False
    if link and user is None:
        raise HTTPException(status_code=401, detail="sign in first to link an account")
    code = await codes.create_code(
        request.app.state.redis,
        keys,
        mode="link" if link else "login",
        ttl_seconds=settings.login_code_ttl_seconds,
        link_user_id=str(user.id) if link and user is not None else None,
    )
    expires = sessions.utcnow() + timedelta(seconds=settings.login_code_ttl_seconds)
    return StartResponse(
        code=code,
        deep_link=f"https://t.me/{settings.telegram_bot_username}?start=login_{code}",
        expires_at=expires.isoformat(),
    )


@router.get("/auth/telegram/status", response_model=StatusResponse)
async def telegram_status(
    request: Request,
    response: Response,
    code: str,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> StatusResponse:
    settings: Settings = request.app.state.settings
    keys: RedisKeys = request.app.state.keys
    redis: Any = request.app.state.redis
    await _check_rate(request, "status", STATUS_LIMIT)
    state = await codes.lookup(redis, keys, code)
    if state is None:
        return StatusResponse(status="expired")
    status = state.get("status")
    if status == "pending":
        return StatusResponse(status="pending")
    taken = await codes.consume(redis, keys, code)  # single use: only one poller wins
    if taken is None:
        return StatusResponse(status="expired")
    if status == "conflict":
        return StatusResponse(status="conflict")
    if taken.get("mode") == "link":
        return StatusResponse(status="done")
    user_id = taken.get("user_id")
    user = await repo.get_user(db, UUID(user_id)) if user_id else None
    if user is None:
        return StatusResponse(status="expired")
    token = await sessions.create(
        db,
        settings,
        user_id=user.id,
        user_agent=request.headers.get("user-agent"),
        ip=client_ip(request, settings),
    )
    sessions.set_cookie(response, settings, token)
    return StatusResponse(status="done", user=await _build_me(db, user))


@router.get("/me", response_model=Me)
async def me(
    user: Annotated[User, Depends(current_user)], db: Annotated[AsyncSession, Depends(get_db)]
) -> Me:
    return await _build_me(db, user)


@router.post("/auth/logout", status_code=204)
async def logout(request: Request, db: Annotated[AsyncSession, Depends(get_db)]) -> Response:
    settings: Settings = request.app.state.settings
    token = request.cookies.get(sessions.COOKIE_NAME)
    if token:
        await sessions.revoke(db, settings, token)
    response = Response(status_code=204)
    sessions.clear_cookie(response, settings)
    return response
