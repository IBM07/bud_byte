"""Typed wrappers around redis-py calls whose stubs are incomplete."""

from __future__ import annotations

from typing import Any, cast
from urllib.parse import parse_qs, urlsplit

from redis.asyncio import Redis

# Bound every network wait so a silently dead connection cannot hang the worker forever.
SOCKET_CONNECT_TIMEOUT_SECONDS = 5.0
# Headroom on top of the longest blocking command a caller issues.
SOCKET_TIMEOUT_MARGIN_SECONDS = 10.0


def redis_from_url(url: str, *, block_seconds: float = 0.0) -> Redis:
    """Create a client. Pass the longest BLPOP wait so idle polls never hit the socket timeout."""
    # redis-py lets URL query options override keyword arguments, which would undo the
    # derived timeout and make every idle wait fail.
    if "socket_timeout" in parse_qs(urlsplit(url).query):
        raise ValueError("BUDBYTE_REDIS_URL must not set socket_timeout; it is derived")
    return cast(
        Redis,
        cast(Any, Redis).from_url(
            url,
            decode_responses=True,
            socket_connect_timeout=SOCKET_CONNECT_TIMEOUT_SECONDS,
            socket_timeout=block_seconds + SOCKET_TIMEOUT_MARGIN_SECONDS,
        ),
    )


async def ping(redis: Redis) -> None:
    await cast(Any, redis).ping()


async def close(redis: Redis) -> None:
    await cast(Any, redis).aclose()
