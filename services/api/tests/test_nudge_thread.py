"""A nudge joins the user's chat thread, under the same lock as ordinary turns."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, cast

import fakeredis
import pytest
from langgraph.checkpoint.memory import InMemorySaver

from budbyte_api.chat.service import ChatService, TurnBusy
from budbyte_api.graphs import build_graph
from budbyte_api.redis_keys import RedisKeys

NOW = datetime(2026, 12, 28, 14, 0, tzinfo=UTC)


def _chat(redis: fakeredis.FakeAsyncRedis, keys: RedisKeys, **kw: Any) -> ChatService:
    gateway = cast(Any, object())  # appending never calls a model
    graph = build_graph(gateway, InMemorySaver(), canary="C", clock=lambda: NOW)
    return ChatService(graph, redis, keys, **kw)


async def _add(chat: ChatService, turn_id: str, text: str = "Now: call Sam") -> None:
    await chat.append_buddy_turn("u1", turn_id=turn_id, text=text, channel="telegram", at=NOW)


async def test_a_nudge_is_added_once_and_the_lock_is_freed(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys
) -> None:
    chat = _chat(fake_redis, keys)
    await _add(chat, "n1")
    await _add(chat, "n1")
    await _add(chat, "n2", "Now: pay rent")
    assert await chat.history("u1") == [
        {
            "id": "n1",
            "role": "buddy",
            "text": "Now: call Sam",
            "at": NOW.isoformat(),
            "channel": "telegram",
        },
        {
            "id": "n2",
            "role": "buddy",
            "text": "Now: pay rent",
            "at": NOW.isoformat(),
            "channel": "telegram",
        },
    ]
    assert await chat.history("u2") == []
    assert await fake_redis.exists(keys.turn_lock("u1")) == 0


async def test_it_waits_for_a_running_turn(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys
) -> None:
    await fake_redis.set(keys.turn_lock("u1"), "someone")
    chat = _chat(fake_redis, keys, lock_timeout=0)
    with pytest.raises(TurnBusy):
        await _add(chat, "n1")
    assert await fake_redis.get(keys.turn_lock("u1")) == "someone"
    assert await chat.history("u1") == []
