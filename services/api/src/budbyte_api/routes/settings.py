"""BYOK provider keys and daily usage. Keys are never returned or logged."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated, Literal

import structlog
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from budbyte_api import repo
from budbyte_api.auth.deps import current_user
from budbyte_api.auth.rate import check_rate
from budbyte_api.commitments import store
from budbyte_api.commitments.types import NudgeEntry
from budbyte_api.deps import Db
from budbyte_api.llm.byok import (
    EncryptionNotConfiguredError,
    encrypt_key,
    encryption_configured,
    last4,
)
from budbyte_api.llm.factory import shared_providers
from budbyte_api.llm.gateway import Gateway
from budbyte_api.llm.providers import ProviderError
from budbyte_api.llm.quota import RedisQuotaGuard
from budbyte_api.models import User
from budbyte_api.nudges import index
from budbyte_api.nudges import prefs as nudge_prefs
from budbyte_api.nudges.prefs import NudgePrefs
from budbyte_api.settings import Settings

router = APIRouter(tags=["settings"])
KEY_SAVE_LIMIT = 20  # per user per window: each save makes a provider call
NUDGE_SAVE_LIMIT = 60  # per user per window
log = structlog.get_logger()

LABELS = {
    "groq": "Groq",
    "gemini": "Google Gemini",
    "mistral": "Mistral",
    "openrouter": "OpenRouter",
    "nvidia": "NVIDIA NIM",
    "cloudflare": "Cloudflare Workers AI",
}

CurrentUser = Annotated[User, Depends(current_user)]


class ByokInfo(BaseModel):
    last4: str


class ProviderOut(BaseModel):
    id: str
    label: str
    shared_available: bool
    byok: ByokInfo | None


class ProviderKeyIn(BaseModel):
    api_key: str = Field(min_length=8, max_length=512)


class UsageOut(BaseModel):
    tier: Literal["full", "small", "no_llm", "queued"]
    credits_used: int
    credits_limit: int
    byok: bool


def _gateway(request: Request) -> Gateway:
    return request.app.state.gateway


def _settings(request: Request) -> Settings:
    return request.app.state.settings


@router.get("/settings/providers", response_model=list[ProviderOut])
async def list_providers(request: Request, user: CurrentUser, db: Db) -> list[ProviderOut]:
    gateway = _gateway(request)
    shared = shared_providers(_settings(request), gateway.chains)
    mine = {row.provider: row.last4 for row in await repo.list_provider_keys(db, user.id)}
    return [
        ProviderOut(
            id=pid,
            label=LABELS.get(pid, pid),
            shared_available=pid in shared,
            byok=ByokInfo(last4=mine[pid]) if pid in mine else None,
        )
        for pid, spec in gateway.chains.providers.items()
        if spec.own_keys
    ]


@router.put(
    "/settings/providers/{provider}",
    status_code=204,
    response_class=Response,
    responses={422: {"model": dict[str, str]}},
)
async def put_provider(
    provider: str, body: ProviderKeyIn, request: Request, user: CurrentUser, db: Db
) -> Response:
    gateway = _gateway(request)
    if provider not in gateway.chains.providers:
        raise HTTPException(status_code=404, detail="unknown provider")
    settings = _settings(request)
    if not encryption_configured(settings):
        raise HTTPException(status_code=503, detail="key storage is not configured")
    await check_rate(request, "byok", str(user.id), KEY_SAVE_LIMIT)
    api_key = body.api_key.strip()
    try:
        valid = await gateway.validate_key(provider, api_key)
    except ValueError:
        return JSONResponse(status_code=422, content={"error": "provider_unavailable"})
    except ProviderError as exc:
        log.warning("byok_validate_failed", provider=provider, reason=exc.reason)
        return JSONResponse(status_code=502, content={"error": "validation_failed"})
    if not valid:
        return JSONResponse(status_code=422, content={"error": "invalid_key"})
    try:
        ciphertext = encrypt_key(settings, api_key)
    except EncryptionNotConfiguredError:
        raise HTTPException(status_code=503, detail="key storage is not configured") from None
    await repo.upsert_provider_key(
        db, user_id=user.id, provider=provider, ciphertext=ciphertext, last4=last4(api_key)
    )
    log.info("byok_key_saved", provider=provider)
    return Response(status_code=204)


@router.delete("/settings/providers/{provider}", status_code=204, response_class=Response)
async def delete_provider(provider: str, request: Request, user: CurrentUser, db: Db) -> Response:
    if provider not in _gateway(request).chains.providers:
        raise HTTPException(status_code=404, detail="unknown provider")
    await repo.delete_provider_key(db, user_id=user.id, provider=provider)
    log.info("byok_key_deleted", provider=provider)
    return Response(status_code=204)


@router.get("/usage/today", response_model=UsageOut)
async def usage_today(request: Request, user: CurrentUser, db: Db) -> UsageOut:
    byok = bool(await repo.list_provider_keys(db, user.id))
    guard = _gateway(request).quota
    if isinstance(guard, RedisQuotaGuard):
        usage = await guard.today(str(user.id), byok)
        return UsageOut(
            tier=usage.tier,
            credits_used=usage.credits_used,
            credits_limit=usage.credits_limit,
            byok=byok,
        )
    return UsageOut(
        tier="full", credits_used=0, credits_limit=_settings(request).user_daily_credits, byok=byok
    )


@router.get("/settings/nudges", response_model=NudgePrefs)
async def get_nudges(user: CurrentUser, db: Db) -> NudgePrefs:
    return await nudge_prefs.load(db, user.id)


@router.put("/settings/nudges", response_model=NudgePrefs)
async def put_nudges(
    body: NudgePrefs, request: Request, background: BackgroundTasks, user: CurrentUser, db: Db
) -> NudgePrefs:
    """Replace all nudge settings; a field left out goes back to its default."""
    await check_rate(request, "nudges", str(user.id), NUDGE_SAVE_LIMIT)
    now = datetime.now(UTC)
    held = (await nudge_prefs.load(db, user.id)).paused_until
    at = await nudge_prefs.save(db, user.id, body, tz=user.timezone, now=now)
    released: list[NudgeEntry] = []
    if held is not None and held > now and (body.paused_until is None or body.paused_until < held):
        released = await store.release_paused(db, user.id, held, now=now)
    # Background tasks run after the response, so after ``Db`` has committed.
    state = request.app.state
    background.add_task(index.set_checkin, state.redis, state.keys, user.id, at)
    background.add_task(index.sync, state.redis, state.keys, user.id, released)
    return body
