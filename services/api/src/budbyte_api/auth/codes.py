"""Short-lived sign-in codes in Redis (Telegram deep-link login and account linking).

The raw code only ever travels browser <-> user <-> bot. Redis keys use sha256(code), so a
Redis dump cannot be replayed. State machine: ``pending`` -> ``done`` | ``conflict`` |
``denied``, moved atomically (WATCH/MULTI); a finished code is consumed with GETDEL so it
works exactly once.

A link can be forwarded, so opening it proves nothing. Each code carries a two-digit ``number``
that only the requesting web page shows (the user taps it in Telegram, among ``options``), and
the hash of a cookie that only the requesting browser holds (needed to collect the result).
"""

from __future__ import annotations

import hashlib
import json
import secrets
from typing import Any, Literal, TypedDict

from redis.exceptions import WatchError

from budbyte_api.redis_keys import RedisKeys

CodeMode = Literal["login", "link"]
CodeStatus = Literal["pending", "done", "conflict", "denied"]
_TRANSITION_RETRIES = 3
_CHOICES = 3


class CodeState(TypedDict, total=False):
    status: CodeStatus
    mode: CodeMode
    link_user_id: str
    user_id: str
    number: str
    options: list[str]
    browser: str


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
    browser_token: str,
    link_user_id: str | None = None,
) -> tuple[str, str]:
    """Returns ``(code, number)``: the number is for the requesting page to show."""
    code = new_code()
    rng = secrets.SystemRandom()
    options = [str(n) for n in rng.sample(range(10, 100), _CHOICES)]
    number = rng.choice(options)
    state: CodeState = {
        "status": "pending",
        "mode": mode,
        "number": number,
        "options": options,
        "browser": hash_code(browser_token),
    }
    if link_user_id is not None:
        state["link_user_id"] = link_user_id
    await redis.set(keys.login_code(hash_code(code)), json.dumps(state), ex=ttl_seconds)
    return code, number


def same_browser(state: CodeState, browser_token: str | None) -> bool:
    if not browser_token:
        return False
    return secrets.compare_digest(state.get("browser", ""), hash_code(browser_token))


async def lookup(redis: Any, keys: RedisKeys, code: str) -> CodeState | None:
    raw = await redis.get(keys.login_code(hash_code(code)))
    return None if raw is None else json.loads(raw)


async def transition(
    redis: Any,
    keys: RedisKeys,
    code: str,
    *,
    status: Literal["done", "conflict", "denied"],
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
