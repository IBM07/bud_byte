"""Short-lived sign-in codes in Redis (Telegram deep-link login and account linking).

The raw code only ever travels browser <-> user <-> bot. Redis keys use sha256(code), so a
Redis dump cannot be replayed. State machine: ``pending`` -> ``done`` | ``conflict``, moved
atomically (WATCH/MULTI); a finished code is consumed with GETDEL so it works exactly once.
"""

from __future__ import annotations

import hashlib
import json
import secrets
from typing import Any, Literal, TypedDict

from redis.exceptions import WatchError

from budbyte_api.redis_keys import RedisKeys

CodeMode = Literal["login", "link"]
CodeStatus = Literal["pending", "done", "conflict"]
_TRANSITION_RETRIES = 3


class CodeState(TypedDict, total=False):
    status: CodeStatus
    mode: CodeMode
    link_user_id: str
    user_id: str


def hash_code(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()


def new_code() -> str:
    return secrets.token_urlsafe(16)


async def create_code(
    redis: Any,
    keys: RedisKeys,
    *,
    mode: CodeMode,
    ttl_seconds: int,
    link_user_id: str | None = None,
) -> str:
    code = new_code()
    state: CodeState = {"status": "pending", "mode": mode}
    if link_user_id is not None:
        state["link_user_id"] = link_user_id
    await redis.set(keys.login_code(hash_code(code)), json.dumps(state), ex=ttl_seconds)
    return code


async def lookup(redis: Any, keys: RedisKeys, code: str) -> CodeState | None:
    raw = await redis.get(keys.login_code(hash_code(code)))
    return None if raw is None else json.loads(raw)


async def transition(
    redis: Any,
    keys: RedisKeys,
    code: str,
    *,
    status: Literal["done", "conflict"],
    user_id: str | None = None,
) -> bool:
    """Move a pending code to ``status`` (keeping its TTL). False if gone or not pending."""
    key = keys.login_code(hash_code(code))
    for _ in range(_TRANSITION_RETRIES):
        async with redis.pipeline(transaction=True) as pipe:
            try:
                await pipe.watch(key)
                raw = await pipe.get(key)
                if raw is None:
                    return False
                state: CodeState = json.loads(raw)
                if state.get("status") != "pending":
                    return False
                state["status"] = status
                if user_id is not None:
                    state["user_id"] = user_id
                pipe.multi()
                pipe.set(key, json.dumps(state), keepttl=True)
                await pipe.execute()
                return True
            except WatchError:
                continue
    return False


async def consume(redis: Any, keys: RedisKeys, code: str) -> CodeState | None:
    """Atomically take and delete the code (single use). None if it is gone."""
    raw = await redis.getdel(keys.login_code(hash_code(code)))
    return None if raw is None else json.loads(raw)
