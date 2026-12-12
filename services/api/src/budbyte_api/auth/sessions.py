"""Opaque session tokens. The cookie carries the token; the DB stores HMAC-SHA256(secret, token)."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import Response
from sqlalchemy.ext.asyncio import AsyncSession

from budbyte_api import repo
from budbyte_api.models import Session as SessionRow
from budbyte_api.models import User
from budbyte_api.settings import Settings, secret

FLOW_COOKIE_NAME = "bb_login_flow"
COOKIE_NAME = "bb_session"
_INSECURE_COOKIE_ENVS = ("development", "test")


def new_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(settings: Settings, token: str) -> str:
    key = secret(settings.session_secret)
    if not key:
        raise RuntimeError("BUDBYTE_SESSION_SECRET is required to issue or check sessions")
    return hmac.new(key.encode(), token.encode(), hashlib.sha256).hexdigest()


def utcnow() -> datetime:
    return datetime.now(UTC)


async def create(
    db: AsyncSession,
    settings: Settings,
    *,
    user_id: UUID,
    user_agent: str | None,
    ip: str | None,
) -> str:
    """Store a new session and return the raw token (shown only once, via the cookie)."""
    token = new_token()
    await repo.create_session(
        db,
        user_id=user_id,
        token_hash=hash_token(settings, token),
        expires_at=utcnow() + timedelta(days=settings.session_ttl_days),
        user_agent=user_agent,
        ip=ip,
    )
    return token


async def resolve(
    db: AsyncSession, settings: Settings, token: str
) -> tuple[SessionRow, User] | None:
    return await repo.get_active_session(db, hash_token(settings, token), utcnow())


async def revoke(db: AsyncSession, settings: Settings, token: str) -> None:
    await repo.revoke_session(db, hash_token(settings, token))


def _secure(settings: Settings) -> bool:
    return settings.environment not in _INSECURE_COOKIE_ENVS


def set_cookie(response: Response, settings: Settings, token: str) -> None:
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=settings.session_ttl_days * 86400,
        path="/",
        httponly=True,
        secure=_secure(settings),
        samesite="lax",
    )


def set_flow_cookie(response: Response, settings: Settings, token: str) -> None:
    """Ties a sign-in request to the browser that made it (see ``auth.codes``)."""
    response.set_cookie(
        FLOW_COOKIE_NAME,
        token,
        max_age=settings.login_code_ttl_seconds,
        path="/",
        httponly=True,
        secure=_secure(settings),
        samesite="lax",
    )


def clear_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        COOKIE_NAME, path="/", httponly=True, secure=_secure(settings), samesite="lax"
    )
