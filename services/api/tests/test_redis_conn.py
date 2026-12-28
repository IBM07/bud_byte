"""A dropped Redis connection must not fail the request that finds out (issue 8)."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from typing import Any

import pytest

from budbyte_api.redis_conn import close, ping, redis_from_url


class CuttingServer:
    """Speaks just enough RESP for PING. Closes the connection, unanswered, ``cuts`` times,
    after the first PING was answered."""

    def __init__(self, cuts: int) -> None:
        self.cuts = cuts
        self.pings = 0

    async def handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            while line := await reader.readline():
                args: list[bytes] = []
                for _ in range(int(line[1:])):
                    size = int((await reader.readline())[1:])
                    args.append((await reader.readexactly(size + 2))[:-2].upper())
                if args[0] != b"PING":
                    writer.write(b"-ERR unknown command\r\n" if args[0] == b"HELLO" else b"+OK\r\n")
                    continue
                self.pings += 1
                if self.pings > 1 and self.cuts > 0:
                    self.cuts -= 1
                    return
                writer.write(b"+PONG\r\n")
        finally:
            writer.close()


@pytest.fixture
async def serve() -> AsyncIterator[Any]:
    servers: list[asyncio.Server] = []

    async def start(cuts: int) -> str:
        server = await asyncio.start_server(CuttingServer(cuts).handle, "127.0.0.1", 0)
        servers.append(server)
        return f"redis://127.0.0.1:{server.sockets[0].getsockname()[1]}/0?protocol=2"

    yield start
    for server in servers:
        server.close()


async def test_a_cut_connection_is_replaced_and_the_command_sent_again(serve: Any) -> None:
    redis = redis_from_url(await serve(cuts=1))
    try:
        await ping(redis)
        await ping(redis)
    finally:
        await close(redis)


async def test_a_server_that_keeps_cutting_still_fails(serve: Any) -> None:
    from redis.exceptions import ConnectionError as RedisConnectionError

    redis = redis_from_url(await serve(cuts=50))
    try:
        await ping(redis)
        with pytest.raises(RedisConnectionError):
            await ping(redis)
    finally:
        await close(redis)
