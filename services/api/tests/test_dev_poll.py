"""budbyte-dev-poll: refuses production, polls getUpdates through ingest_update."""

from __future__ import annotations

import asyncio
import json
from typing import Any

import fakeredis
import pytest

from budbyte_api.cli import DevPollRefusedError, check_dev_poll_allowed, poll_updates
from budbyte_api.queue import Lane
from budbyte_api.redis_keys import RedisKeys
from budbyte_api.settings import Settings

from .conftest import tg_update


def test_refuses_the_production_environment(settings: Settings) -> None:
    with pytest.raises(DevPollRefusedError, match="production"):
        check_dev_poll_allowed(settings.model_copy(update={"environment": "production"}))


def test_refuses_the_prod_prefix(settings: Settings) -> None:
    with pytest.raises(DevPollRefusedError, match="prod:"):
        check_dev_poll_allowed(settings.model_copy(update={"redis_key_prefix": "prod:"}))


def test_allows_a_dev_prefix(settings: Settings) -> None:
    check_dev_poll_allowed(settings.model_copy(update={"redis_key_prefix": "dev:"}))


class FakeTg:
    def __init__(self, batches: list[list[dict[str, Any]]], stop: asyncio.Event) -> None:
        self.batches = batches
        self.stop = stop
        self.offsets: list[int | None] = []

    async def get_updates(
        self, offset: int | None, *, wait_seconds: int = 25
    ) -> list[dict[str, Any]]:
        self.offsets.append(offset)
        if not self.batches:
            self.stop.set()
            return []
        return self.batches.pop(0)


async def _queued(r: fakeredis.FakeAsyncRedis, keys: RedisKeys) -> list[dict[str, Any]]:
    raw = await r.lrange(keys.queue(Lane.INTERACTIVE.value), 0, -1)  # type: ignore[misc]
    return [json.loads(x) for x in raw]


async def test_poll_feeds_updates_to_ingest_and_tracks_the_offset(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys
) -> None:
    stop = asyncio.Event()
    tg = FakeTg(
        [
            [tg_update(10, "one"), tg_update(11, "two")],
            [tg_update(12, "three")],
        ],
        stop,
    )
    n = await asyncio.wait_for(poll_updates(tg, fake_redis, keys, stop), 5)
    assert n == 3
    assert tg.offsets == [None, 12, 13]
    assert [j["text"] for j in await _queued(fake_redis, keys)] == ["one", "two", "three"]


async def test_poll_ignores_non_private_and_unparseable_updates(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys
) -> None:
    group = tg_update(20, "grp")
    group["message"]["chat"]["type"] = "group"
    stop = asyncio.Event()
    tg = FakeTg([[group, {"update_id": 21, "message": "garbage"}, tg_update(22, "ok")]], stop)
    await asyncio.wait_for(poll_updates(tg, fake_redis, keys, stop), 5)
    assert [j["text"] for j in await _queued(fake_redis, keys)] == ["ok"]
    assert tg.offsets[1] == 23


async def test_poll_returns_immediately_when_already_stopped(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys
) -> None:
    stop = asyncio.Event()
    stop.set()
    tg = FakeTg([[tg_update(1)]], stop)
    assert await poll_updates(tg, fake_redis, keys, stop) == 0
    assert tg.offsets == []
