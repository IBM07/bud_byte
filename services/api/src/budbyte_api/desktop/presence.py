"""Which PCs are connected right now, and how to wake the process that holds their line."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any
from uuid import UUID

from budbyte_api.redis_keys import RedisKeys

REFRESH_SECONDS = 300
EXPIRE_SECONDS = 660  # survives one missed refresh


async def set_online(redis: Any, keys: RedisKeys, device_id: UUID, *, line: str = "1") -> None:
    """``line``: which connection says so."""
    await redis.set(keys.device_online(str(device_id)), line, ex=EXPIRE_SECONDS)


async def set_offline(
    redis: Any, keys: RedisKeys, device_id: UUID, *, line: str | None = None
) -> None:
    """With ``line``, only if the PC has not connected again since, perhaps to another server."""
    key = keys.device_online(str(device_id))
    if line is None or await redis.get(key) == line:
        await redis.delete(key)


async def online(redis: Any, keys: RedisKeys, device_ids: Sequence[UUID]) -> set[UUID]:
    if not device_ids:
        return set()
    found = await redis.mget([keys.device_online(str(d)) for d in device_ids])
    return {d for d, value in zip(device_ids, found, strict=True) if value is not None}


async def wake(redis: Any, keys: RedisKeys, device_id: UUID) -> None:
    """Something about this PC changed in Postgres. Call it after the commit."""
    await redis.publish(keys.device_wake(), str(device_id))
