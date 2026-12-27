"""Auth API: Telegram deep-link sign-in, account linking, /me, logout."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Annotated, Any, Literal
from uuid import UUID

import structlog
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from budbyte_api import repo
from budbyte_api.auth import codes, sessions
from budbyte_api.auth.deps import current_user, optional_user
from budbyte_api.auth.net import client_ip
from budbyte_api.auth.rate import check_rate
from budbyte_api.commitments.store import rebase_dates
from budbyte_api.deps import Db
from budbyte_api.models import User
from budbyte_api.nudges import index, prefs
from budbyte_api.redis_keys import RedisKeys
from budbyte_api.settings import Settings
from budbyte_api.timezones import is_timezone

router = APIRouter(tags=["auth"])
log = structlog.get_logger()

START_LIMIT = 10
STATUS_LIMIT = 500  # 1.5 s polling over a 10-min code needs ~400


class StartRequest(BaseModel):
    link: bool = False


class StartResponse(BaseModel):
    code: str
    deep_link: str
    expires_at: str
    match_number: str  # shown on the page; the user taps the same one in Telegram


class StatusRequest(BaseModel):
    code: str = Field(max_length=64)


class IdentityOut(BaseModel):
    kind: str
    username: str | None


class Me(BaseModel):
    id: str
    display_name: str
    timezone: str
    timezone_confirmed: bool  # False: nobody has set it yet, so times are read as UTC
    is_admin: bool
    identities: list[IdentityOut]


class MeUpdate(BaseModel):
    timezone: str = Field(max_length=64)

    @field_validator("timezone")
    @classmethod
    def _known_zone(cls, value: str) -> str:
        if not is_timezone(value):
            raise ValueError("unknown time zone")
        return value


class StatusResponse(BaseModel):
    status: Literal["pending", "done", "expired", "conflict", "denied"]
    user: Me | None = None


async def _build_me(db: AsyncSession, user: User) -> Me:
    identities = await repo.list_identities(db, user.id)
    return Me(
        id=str(user.id),
        display_name=user.display_name,
        timezone=user.timezone,
        timezone_confirmed=bool(user.timezone_confirmed),
        is_admin=user.is_admin,
        identities=[IdentityOut(kind=i.kind, username=i.username) for i in identities],
    )


@router.post("/auth/telegram/start", response_model=StartResponse)
async def telegram_start(
    request: Request,
    response: Response,
    user: Annotated[User | None, Depends(optional_user)],
    body: StartRequest | None = None,
) -> StartResponse:
    settings: Settings = request.app.state.settings
    keys: RedisKeys = request.app.state.keys
    if not settings.telegram_bot_username:
        raise HTTPException(status_code=503, detail="telegram sign-in is not configured")
    await check_rate(request, "start", client_ip(request, settings), START_LIMIT)
    link = body.link if body else False
    if link and user is None:
        raise HTTPException(status_code=401, detail="sign in first to link an account")
    # Reused if present, so two sign-in tabs in one browser do not cancel each other.
    browser = request.cookies.get(sessions.FLOW_COOKIE_NAME) or sessions.new_token()
    code, number = await codes.create_code(
        request.app.state.redis,
        keys,
        mode="link" if link else "login",
        ttl_seconds=settings.login_code_ttl_seconds,
        browser_token=browser,
        link_user_id=str(user.id) if link and user is not None else None,
    )
    sessions.set_flow_cookie(response, settings, browser)
    expires = sessions.utcnow() + timedelta(seconds=settings.login_code_ttl_seconds)
    return StartResponse(
        code=code,
        deep_link=f"https://t.me/{settings.telegram_bot_username}?start=login_{code}",
        expires_at=expires.isoformat(),
        match_number=number,
    )


# POST, not GET: it sets the session cookie, so no link or image may trigger it.
@router.post("/auth/telegram/status", response_model=StatusResponse)
async def telegram_status(
    request: Request,
    response: Response,
    body: StatusRequest,
    db: Db,
) -> StatusResponse:
    settings: Settings = request.app.state.settings
    keys: RedisKeys = request.app.state.keys
    redis: Any = request.app.state.redis
    await check_rate(request, "status", client_ip(request, settings), STATUS_LIMIT)
    code = body.code
    state = await codes.lookup(redis, keys, code)
    if state is None or not codes.same_browser(
        state, request.cookies.get(sessions.FLOW_COOKIE_NAME)
    ):
        return StatusResponse(status="expired")
    status = state.get("status")
    if status == "pending":
        return StatusResponse(status="pending")
    taken = await codes.consume(redis, keys, code)  # single use: only one poller wins
    if taken is None:
        return StatusResponse(status="expired")
    if status == "conflict" or status == "denied":
        return StatusResponse(status=status)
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
async def me(user: Annotated[User, Depends(current_user)], db: Db) -> Me:
    return await _build_me(db, user)


@router.patch("/me", response_model=Me)
async def update_me(
    body: MeUpdate,
    request: Request,
    background: BackgroundTasks,
    user: Annotated[User, Depends(current_user)],
    db: Db,
) -> Me:
    old = user.timezone
    if body.timezone != old:
        old = await repo.lock_timezone(db, user.id)
    if body.timezone != old:
        now = datetime.now(UTC)
        await rebase_dates(db, user.id, old_tz=old, new_tz=body.timezone, now=now)
        at = await prefs.reschedule_checkin(db, user.id, tz=body.timezone, now=now)
        if at is not None:  # runs after the commit
            state = request.app.state
            background.add_task(index.set_checkin, state.redis, state.keys, user.id, at)
    await repo.set_timezone(db, user_id=user.id, timezone=body.timezone)
    updated = await _build_me(db, user)
    return updated.model_copy(update={"timezone": body.timezone, "timezone_confirmed": True})


@router.post("/auth/logout", status_code=204)
async def logout(request: Request, db: Db) -> Response:
    settings: Settings = request.app.state.settings
    token = request.cookies.get(sessions.COOKIE_NAME)
    if token:
        await sessions.revoke(db, settings, token)
    response = Response(status_code=204)
    sessions.clear_cookie(response, settings)
    return response
