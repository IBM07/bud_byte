"""Fixed-window request limits in Redis."""

from __future__ import annotations

from typing import Any

import structlog
from fastapi import HTTPException, Request

from budbyte_api.redis_keys import RedisKeys

log = structlog.get_logger()

RATE_WINDOW_SECONDS = 600


async def allowed(
    redis: Any, keys: RedisKeys, scope: str, ident: str, limit: int, *, window: int
) -> bool:
    """Count one call. False once ``ident`` made more than ``limit`` in ``window`` seconds."""
    key = keys.auth_rate(scope, ident)
    async with redis.pipeline(transaction=True) as pipe:
        pipe.set(key, 0, ex=window, nx=True)
        pipe.incr(key)
        _, count = await pipe.execute()
    return int(count) <= limit


async def check_rate(
    request: Request, scope: str, ident: str, limit: int, *, window: int = RATE_WINDOW_SECONDS
) -> None:
    """Allow ``limit`` calls per ``ident`` per ``window`` seconds, then 429."""
    state = request.app.state
    if not await allowed(state.redis, state.keys, scope, ident, limit, window=window):
        log.warning("auth.rate_limited", scope=scope)
        raise HTTPException(status_code=429, detail="too many requests")
