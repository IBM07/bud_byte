"""Pairing codes in Redis, on the pattern of ``auth.codes``.

pending -> claimed (a user typed the code) -> confirmed (and picked the number the PC shows)
-> done, or denied after a wrong number. Every step is atomic and keeps the ten minutes. The
stored key is a hash, and only the PC that asked, proven by its key, can read the answer."""

from __future__ import annotations

import json
import secrets
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal, NotRequired, TypedDict
from uuid import UUID

from redis.exceptions import WatchError

from budbyte_api.auth.codes import hash_code
from budbyte_api.redis_keys import RedisKeys
from budbyte_protocol.signing import pair_text, plain_code, proves, public_key_from_text

TTL_SECONDS = 600
CLAIM_LIMIT = 10  # per user: codes can't be guessed
_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # nothing that looks like something else
_HALF = 4
_CHOICES = 3
_RETRIES = 3

Outcome = Literal["pending", "done", "denied", "expired"]


class _State(TypedDict):
    status: Literal["pending", "claimed", "confirmed", "done", "denied"]
    name: str
    public_key: str
    number: str
    options: list[str]
    user_id: NotRequired[str]
    device_id: NotRequired[str]
    owner: NotRequired[str]


@dataclass(frozen=True, slots=True)
class Claim:
    name: str
    options: list[str]


@dataclass(frozen=True, slots=True)
class Confirmed:
    name: str
    public_key: str


@dataclass(frozen=True, slots=True)
class Collected:
    status: Outcome
    device_id: UUID | None = None
    owner: str | None = None


def _key(keys: RedisKeys, code: str) -> str:
    return keys.pair_code(hash_code(plain_code(code)))


async def start(redis: Any, keys: RedisKeys, *, name: str, public_key: str) -> tuple[str, str]:
    """``(code, number)``, both for the PC to show."""
    code = "-".join("".join(secrets.choice(_ALPHABET) for _ in range(_HALF)) for _ in range(2))
    rng = secrets.SystemRandom()
    options = [str(n) for n in rng.sample(range(10, 100), _CHOICES)]
    state: _State = {
        "status": "pending",
        "name": name,
        "public_key": public_key,
        "number": rng.choice(options),
        "options": options,
    }
    await redis.set(_key(keys, code), json.dumps(state), ex=TTL_SECONDS)
    return code, state["number"]


async def _change(
    redis: Any, keys: RedisKeys, code: str, step: Callable[[_State], _State | None]
) -> _State | None:
    """Apply ``step`` to the stored state. None if the code is gone or the step refused."""
    key = _key(keys, code)
    for _ in range(_RETRIES):
        async with redis.pipeline(transaction=True) as pipe:
            try:
                await pipe.watch(key)
                raw = await pipe.get(key)
                new = step(json.loads(raw)) if raw is not None else None
                if new is None:
                    return None
                pipe.multi()
                # xx: a code that ran out in between must not come back without an end.
                pipe.set(key, json.dumps(new), keepttl=True, xx=True)
                (saved,) = await pipe.execute()
                return new if saved else None
            except WatchError:
                continue
    return None


async def claim(redis: Any, keys: RedisKeys, code: str, user_id: UUID) -> Claim | None:
    """The user typed the code. It is theirs from now on."""

    def step(state: _State) -> _State | None:
        mine = state["status"] == "claimed" and state.get("user_id") == str(user_id)
        if state["status"] != "pending" and not mine:
            return None
        return {**state, "status": "claimed", "user_id": str(user_id)}

    state = await _change(redis, keys, code, step)
    return Claim(state["name"], state["options"]) if state is not None else None


async def confirm(
    redis: Any, keys: RedisKeys, code: str, user_id: UUID, number: str
) -> Confirmed | None:
    """One try: a wrong number ends the request."""

    def step(state: _State) -> _State | None:
        if state["status"] != "claimed" or state.get("user_id") != str(user_id):
            return None
        right = secrets.compare_digest(state["number"].encode(), number.encode())
        return {**state, "status": "confirmed" if right else "denied"}

    state = await _change(redis, keys, code, step)
    if state is None or state["status"] != "confirmed":
        return None
    return Confirmed(state["name"], state["public_key"])


async def confirmed(redis: Any, keys: RedisKeys, code: str, user_id: UUID) -> bool:
    """This user already connected the PC with this code: a second tap changes nothing."""
    raw = await redis.get(_key(keys, code))
    state: dict[str, Any] = json.loads(raw) if raw is not None else {}
    return state.get("status") in ("confirmed", "done") and state.get("user_id") == str(user_id)


async def finish(redis: Any, keys: RedisKeys, code: str, device_id: UUID, *, owner: str) -> None:
    """The PC is saved; let it collect its id."""

    def step(state: _State) -> _State | None:
        if state["status"] != "confirmed":
            return None
        return {**state, "status": "done", "device_id": str(device_id), "owner": owner}

    await _change(redis, keys, code, step)


async def collect(redis: Any, keys: RedisKeys, code: str, signature: str) -> Collected:
    """What became of the code. A stranger learns no more than about a code that never was."""
    raw = await redis.get(_key(keys, code))
    if raw is None:
        return Collected("expired")
    state: _State = json.loads(raw)
    if not proves(public_key_from_text(state["public_key"]), pair_text(code), signature):
        return Collected("expired")
    if state["status"] == "done":
        return Collected("done", UUID(state.get("device_id")), state.get("owner"))
    return Collected("denied" if state["status"] == "denied" else "pending")
