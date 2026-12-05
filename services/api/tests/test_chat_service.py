"""ChatService: per-user turn lock around run_turn (spec D5). No test really sleeps."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from typing import Any

import fakeredis
import pytest

from budbyte_api.chat import service as service_mod
from budbyte_api.chat.service import ChatService, TurnBusy
from budbyte_api.graphs import TurnDelta, TurnDone, TurnEvent
from budbyte_api.redis_keys import RedisKeys


class FakeTime:
    """Injected clock + waiter: waiting advances the clock instead of sleeping."""

    def __init__(self) -> None:
        self.now = 0.0
        self.waits: list[float] = []

    def clock(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.waits.append(seconds)
        self.now += seconds
        await asyncio.sleep(0)  # let other tasks run


def _svc(redis: fakeredis.FakeAsyncRedis, keys: RedisKeys, t: FakeTime, **kw: Any) -> ChatService:
    return ChatService(
        object(),  # type: ignore[arg-type]  # run_turn is patched
        redis,
        keys,
        sleep=t.sleep,
        clock=t.clock,
        **kw,
    )


async def _drain(it: AsyncIterator[TurnEvent]) -> list[TurnEvent]:
    return [e async for e in it]


@pytest.fixture
def gate(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """A fake run_turn that records order and can be held open / made to fail."""
    state: dict[str, Any] = {
        "log": [],
        "hold": None,
        "entered": asyncio.Event(),
        "fail": None,
    }

    async def fake_run_turn(
        _graph: object, *, user_id: str, channel: str, text: str, **_k: object
    ) -> AsyncIterator[TurnEvent]:
        state["log"].append(f"start:{text}")
        state["entered"].set()
        if state["hold"] is not None:
            await state["hold"].wait()
        if state["fail"] is not None:
            raise state["fail"]
        yield TurnDelta(f"re:{text}")
        state["log"].append(f"end:{text}")
        yield TurnDone(message_id="m", tier="full", text=f"re:{text}")

    monkeypatch.setattr(service_mod, "run_turn", fake_run_turn)
    return state


async def test_turn_yields_graph_events_and_releases_the_lock(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys, gate: dict[str, Any]
) -> None:
    svc = _svc(fake_redis, keys, FakeTime())
    events = await _drain(svc.turn("u1", "web", "hi"))
    assert events == [TurnDelta("re:hi"), TurnDone("m", "full", "re:hi")]
    assert await fake_redis.exists(keys.turn_lock("u1")) == 0


async def test_concurrent_turns_for_one_user_serialize(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys, gate: dict[str, Any]
) -> None:
    gate["hold"] = asyncio.Event()
    t = FakeTime()
    svc = _svc(fake_redis, keys, t)
    first = asyncio.ensure_future(_drain(svc.turn("u1", "web", "a")))
    await asyncio.wait_for(gate["entered"].wait(), 5)
    second = asyncio.ensure_future(_drain(svc.turn("u1", "telegram", "b")))
    for _ in range(5):
        await asyncio.sleep(0)
    assert gate["log"] == ["start:a"]  # b is waiting on the lock
    gate["hold"].set()
    await asyncio.wait_for(asyncio.gather(first, second), 5)
    assert gate["log"] == ["start:a", "end:a", "start:b", "end:b"]


async def test_different_users_do_not_block_each_other(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys, gate: dict[str, Any]
) -> None:
    gate["hold"] = asyncio.Event()
    svc = _svc(fake_redis, keys, FakeTime())
    a = asyncio.ensure_future(_drain(svc.turn("u1", "web", "a")))
    await asyncio.wait_for(gate["entered"].wait(), 5)
    gate["entered"].clear()
    b = asyncio.ensure_future(_drain(svc.turn("u2", "web", "b")))
    await asyncio.wait_for(gate["entered"].wait(), 5)  # u2 started while u1 holds its lock
    gate["hold"].set()
    await asyncio.wait_for(asyncio.gather(a, b), 5)


async def test_wait_times_out_with_turn_busy_and_backs_off(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys, gate: dict[str, Any]
) -> None:
    await fake_redis.set(keys.turn_lock("u1"), "someone-else", px=600_000)
    t = FakeTime()
    svc = _svc(fake_redis, keys, t, lock_timeout=5)
    with pytest.raises(TurnBusy):
        await _drain(svc.turn("u1", "web", "x"))
    assert t.now >= 5
    assert t.waits[0] < t.waits[-1]  # backoff grows
    assert max(t.waits) <= 0.5
    assert gate["log"] == []  # the graph never ran
    assert await fake_redis.get(keys.turn_lock("u1")) == "someone-else"  # not ours to free


async def test_lock_is_released_when_the_turn_raises(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys, gate: dict[str, Any]
) -> None:
    gate["fail"] = RuntimeError("boom")
    svc = _svc(fake_redis, keys, FakeTime())
    with pytest.raises(RuntimeError):
        await _drain(svc.turn("u1", "web", "x"))
    assert await fake_redis.exists(keys.turn_lock("u1")) == 0


async def test_lock_is_released_when_the_consumer_stops_early(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys, gate: dict[str, Any]
) -> None:
    svc = _svc(fake_redis, keys, FakeTime())
    stream = svc.turn("u1", "web", "x")
    await anext(stream)
    assert await fake_redis.exists(keys.turn_lock("u1")) == 1
    await stream.aclose()  # type: ignore[attr-defined]
    assert await fake_redis.exists(keys.turn_lock("u1")) == 0


async def test_release_is_token_safe(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys, gate: dict[str, Any]
) -> None:
    # The lock expired mid-turn and another turn took it: finishing must not free theirs.
    svc = _svc(fake_redis, keys, FakeTime())
    stream = svc.turn("u1", "web", "x")
    await anext(stream)
    await fake_redis.set(keys.turn_lock("u1"), "other-turn", px=600_000)
    await _drain(stream)
    assert await fake_redis.get(keys.turn_lock("u1")) == "other-turn"


async def test_heartbeat_extends_the_lock_while_streaming(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys, gate: dict[str, Any]
) -> None:
    beats: asyncio.Queue[None] = asyncio.Queue()

    second_beat = asyncio.Event()
    calls = 0

    async def beat(_seconds: float) -> None:
        nonlocal calls
        calls += 1
        if calls == 2:
            second_beat.set()  # the first refresh has run
        await beats.get()

    t = FakeTime()
    svc = ChatService(
        object(),  # type: ignore[arg-type]
        fake_redis,
        keys,
        sleep=t.sleep,
        clock=t.clock,
        lock_ttl_ms=60_000,
        heartbeat_sleep=beat,
    )
    stream = svc.turn("u1", "web", "x")
    await anext(stream)
    key = keys.turn_lock("u1")
    await fake_redis.pexpire(key, 50)  # about to expire
    beats.put_nowait(None)
    await asyncio.wait_for(second_beat.wait(), 5)
    assert await fake_redis.pttl(key) > 1_000
    await stream.aclose()  # type: ignore[attr-defined]


async def test_history_delegates_to_the_graph(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[tuple[str, int]] = []

    async def fake_history(_g: object, user_id: str, limit: int = 50) -> list[Any]:
        seen.append((user_id, limit))
        return [{"id": "1"}]

    monkeypatch.setattr(service_mod, "history", fake_history)
    svc = _svc(fake_redis, keys, FakeTime())
    assert await svc.history("u1", 7) == [{"id": "1"}]
    assert seen == [("u1", 7)]


async def test_turn_passes_the_users_time_zone_to_the_graph(
    monkeypatch: pytest.MonkeyPatch, fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys
) -> None:
    seen: list[object] = []

    async def fake_run_turn(_graph: object, **kw: object) -> AsyncIterator[TurnEvent]:
        seen.append(kw.get("timezone"))
        yield TurnDone("m1", "full", "ok")

    monkeypatch.setattr(service_mod, "run_turn", fake_run_turn)
    svc = _svc(fake_redis, keys, FakeTime())
    await _drain(svc.turn("u1", "web", "hi", timezone="Asia/Dubai"))
    assert seen == ["Asia/Dubai"]
