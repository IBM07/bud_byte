"""ChatService: per-user turn lock around run_turn (spec D5). No test really sleeps."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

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

    async def fake_history(
        _g: object, user_id: str, limit: int = 50, *, readable_only: bool = False
    ) -> list[Any]:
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


# --- post-turn memory hook (spec 4.8) -------------------------------------------------------


class FakeEpisodes:
    def __init__(self) -> None:
        self.touches: list[dict[str, Any]] = []
        self.closed: UUID | None = None
        self.error: Exception | None = None

    async def touch(self, user_id: UUID, **kw: Any) -> UUID | None:
        if self.error is not None:
            raise self.error
        self.touches.append({"user_id": user_id, **kw})
        return self.closed


class FakeMemory:
    def __init__(self) -> None:
        self.episodes = FakeEpisodes()


USER = str(uuid4())
USER_AT = "2026-12-13T09:00:00+00:00"


@pytest.fixture
def done_with(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """run_turn fake whose TurnDone carries user_at and a settable memory_saved."""
    state: dict[str, Any] = {"saved": False, "fail": False, "ids": [], "mode": None}

    async def fake(
        _graph: object, *, text: str, message_id: str, **_k: object
    ) -> AsyncIterator[TurnEvent]:
        state["ids"].append(message_id)
        if state["fail"]:
            raise RuntimeError("graph blew up")
        yield TurnDone(
            "b1", "full", f"re:{text}", state["saved"], USER_AT, memory_mode=state["mode"]
        )

    monkeypatch.setattr(service_mod, "run_turn", fake)
    return state


async def _queued(r: fakeredis.FakeAsyncRedis, keys: RedisKeys) -> list[dict[str, Any]]:
    raw: list[str] = await r.lrange(keys.queue("ingest"), 0, -1)  # type: ignore[misc]
    return [json.loads(x) for x in raw]


def _mem_svc(r: fakeredis.FakeAsyncRedis, keys: RedisKeys) -> tuple[ChatService, FakeMemory]:
    mem = FakeMemory()
    return _svc(r, keys, FakeTime(), memory=mem), mem


async def test_ingest_job_is_enqueued_after_the_turn(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys, done_with: dict[str, Any]
) -> None:
    svc, mem = _mem_svc(fake_redis, keys)
    await _drain(svc.turn(USER, "telegram", "my sister is Mia", trust="untrusted"))
    [job] = await _queued(fake_redis, keys)
    assert job["type"] == "memory.ingest"
    assert job["user_id"] == USER
    assert job["message_id"] == done_with["ids"][0]
    assert job["text"] == "my sister is Mia"
    assert job["channel"] == "telegram"
    assert job["trust"] == "untrusted"
    assert job["at"] == USER_AT
    assert job["skip_extract"] is False
    [touch] = mem.episodes.touches
    assert touch["message_id"] == job["message_id"]
    assert touch["at"] == datetime.fromisoformat(USER_AT)  # same stamp as the user turn
    assert touch["channel"] == "telegram"


async def test_ingest_job_carries_the_users_time_zone(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys, done_with: dict[str, Any]
) -> None:
    svc, _ = _mem_svc(fake_redis, keys)
    await _drain(svc.turn(USER, "web", "my sister is Mia", timezone="Asia/Dubai"))
    await _drain(svc.turn(USER, "web", "hello again friend"))
    assert [j["timezone"] for j in await _queued(fake_redis, keys)] == ["Asia/Dubai", "UTC"]


async def test_trust_defaults_to_trusted(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys, done_with: dict[str, Any]
) -> None:
    svc, _ = _mem_svc(fake_redis, keys)
    await _drain(svc.turn(USER, "web", "hello there friend"))
    assert (await _queued(fake_redis, keys))[0]["trust"] == "trusted"


async def test_skip_extract_follows_memory_saved(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys, done_with: dict[str, Any]
) -> None:
    done_with["saved"] = True
    svc, _ = _mem_svc(fake_redis, keys)
    await _drain(svc.turn(USER, "web", "remember my pin"))
    assert (await _queued(fake_redis, keys))[0]["skip_extract"] is True


async def test_forget_turns_skip_background_extraction(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys, done_with: dict[str, Any]
) -> None:
    # "forget that my sister lives in Leeds" must not be re-saved by the ingest extractor.
    done_with["mode"] = "forget"
    svc, _ = _mem_svc(fake_redis, keys)
    await _drain(svc.turn(USER, "web", "forget that my sister lives in Leeds"))
    assert (await _queued(fake_redis, keys))[0]["skip_extract"] is True


async def test_recall_turns_still_extract(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys, done_with: dict[str, Any]
) -> None:
    done_with["mode"] = "recall"
    svc, _ = _mem_svc(fake_redis, keys)
    await _drain(svc.turn(USER, "web", "where did I park, by the way I now drive a Tesla"))
    assert (await _queued(fake_redis, keys))[0]["skip_extract"] is False


async def test_ingest_is_enqueued_before_the_episode_is_touched(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys, done_with: dict[str, Any]
) -> None:
    svc, mem = _mem_svc(fake_redis, keys)
    queued_at_touch: list[int] = []
    original = mem.episodes.touch

    async def spy(user_id: UUID, **kw: Any) -> UUID | None:
        queued_at_touch.append(len(await _queued(fake_redis, keys)))
        return await original(user_id, **kw)

    mem.episodes.touch = spy  # type: ignore[method-assign]
    await _drain(svc.turn(USER, "web", "hello there friend"))
    assert queued_at_touch == [1]


async def test_a_failing_touch_never_drops_extraction(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys, done_with: dict[str, Any]
) -> None:
    svc, mem = _mem_svc(fake_redis, keys)
    mem.episodes.error = RuntimeError("db down")
    await _drain(svc.turn(USER, "web", "my sister is Mia"))
    assert [j["type"] for j in await _queued(fake_redis, keys)] == ["memory.ingest"]


async def test_a_hung_touch_never_drops_extraction(
    fake_redis: fakeredis.FakeAsyncRedis,
    keys: RedisKeys,
    done_with: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(service_mod, "POST_TURN_TIMEOUT_S", 0.4)
    svc, mem = _mem_svc(fake_redis, keys)
    never = asyncio.Event()

    async def hang(user_id: UUID, **kw: Any) -> UUID | None:
        await never.wait()

    mem.episodes.touch = hang  # type: ignore[method-assign]
    await _drain(svc.turn(USER, "web", "my sister is Mia"))
    assert [j["type"] for j in await _queued(fake_redis, keys)] == ["memory.ingest"]


async def test_the_two_post_turn_steps_share_the_three_second_bound() -> None:
    assert service_mod.POST_TURN_TIMEOUT_S <= 3.0


async def test_closed_episode_enqueues_a_summarize_job(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys, done_with: dict[str, Any]
) -> None:
    svc, mem = _mem_svc(fake_redis, keys)
    mem.episodes.closed = uuid4()
    await _drain(svc.turn(USER, "web", "back again after lunch"))
    jobs = await _queued(fake_redis, keys)
    assert [j["type"] for j in jobs] == ["memory.ingest", "episode.summarize"]
    assert jobs[1]["episode_id"] == str(mem.episodes.closed)
    assert jobs[1]["user_id"] == USER


async def test_no_enqueue_when_the_turn_raised(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys, done_with: dict[str, Any]
) -> None:
    done_with["fail"] = True
    svc, mem = _mem_svc(fake_redis, keys)
    with pytest.raises(RuntimeError):
        await _drain(svc.turn(USER, "web", "x"))
    assert await _queued(fake_redis, keys) == []
    assert mem.episodes.touches == []


async def test_a_failing_post_turn_does_not_break_the_turn(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys, done_with: dict[str, Any]
) -> None:
    svc, mem = _mem_svc(fake_redis, keys)
    mem.episodes.error = RuntimeError("db down")
    events = await _drain(svc.turn(USER, "web", "hello there friend"))
    assert isinstance(events[-1], TurnDone)
    assert await fake_redis.exists(keys.turn_lock(USER)) == 0


async def test_an_enqueue_failure_does_not_break_the_turn(
    keys: RedisKeys, done_with: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    async def boom(*_a: object, **_k: object) -> None:
        raise ConnectionError("redis gone")

    redis = fakeredis.FakeAsyncRedis(decode_responses=True)
    svc, _ = _mem_svc(redis, keys)
    monkeypatch.setattr(service_mod, "enqueue", boom)
    events = await _drain(svc.turn(USER, "web", "hello there friend"))
    assert isinstance(events[-1], TurnDone)


async def test_no_memory_means_no_post_turn_work(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys, done_with: dict[str, Any]
) -> None:
    svc = _svc(fake_redis, keys, FakeTime())
    await _drain(svc.turn(USER, "web", "hello there friend"))
    assert await _queued(fake_redis, keys) == []


async def test_the_lock_is_still_held_while_the_post_turn_work_runs(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys, done_with: dict[str, Any]
) -> None:
    svc, mem = _mem_svc(fake_redis, keys)
    seen: list[int] = []
    original = mem.episodes.touch

    async def spy(user_id: UUID, **kw: Any) -> UUID | None:
        seen.append(await fake_redis.exists(keys.turn_lock(USER)))
        return await original(user_id, **kw)

    mem.episodes.touch = spy  # type: ignore[method-assign]
    await _drain(svc.turn(USER, "web", "hello there friend"))
    assert seen == [1]


async def test_a_hung_post_turn_is_cut_off_and_the_turn_finishes(
    fake_redis: fakeredis.FakeAsyncRedis,
    keys: RedisKeys,
    done_with: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from structlog.testing import capture_logs

    monkeypatch.setattr(service_mod, "POST_TURN_TIMEOUT_S", 0.2)
    svc, mem = _mem_svc(fake_redis, keys)
    never = asyncio.Event()

    async def hang(user_id: UUID, **kw: Any) -> UUID | None:
        await never.wait()

    mem.episodes.touch = hang  # type: ignore[method-assign]
    with capture_logs() as logs:
        events = await _drain(svc.turn(USER, "web", "hello there friend"))
    assert isinstance(events[-1], TurnDone)
    assert await fake_redis.exists(keys.turn_lock(USER)) == 0
    failed = [e for e in logs if e["event"] == "memory.post_turn_failed"]
    assert [(e["step"], e["error"]) for e in failed] == [("touch", "TimeoutError")]


async def test_a_stream_failing_after_a_delta_enqueues_nothing(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def fake(_graph: object, **_k: object) -> AsyncIterator[TurnEvent]:
        yield TurnDelta("par")
        raise RuntimeError("stream died")

    monkeypatch.setattr(service_mod, "run_turn", fake)
    svc, mem = _mem_svc(fake_redis, keys)
    stream = svc.turn(USER, "web", "hello there friend")
    assert await anext(stream) == TurnDelta("par")
    with pytest.raises(RuntimeError, match="stream died"):
        await anext(stream)
    assert await _queued(fake_redis, keys) == []
    assert mem.episodes.touches == []
    assert await fake_redis.exists(keys.turn_lock(USER)) == 0


async def test_a_lock_we_took_but_were_not_told_about_is_ours(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The answer to SET NX was lost with the connection, and the client sent it again."""
    real = fake_redis.set

    async def answered_twice(*args: Any, **kwargs: Any) -> Any:
        await real(*args, **kwargs)
        return await real(*args, **kwargs)

    monkeypatch.setattr(fake_redis, "set", answered_twice)
    svc = _svc(fake_redis, keys, FakeTime(), lock_timeout=5)
    token = await svc._acquire(keys.turn_lock("u1"))  # pyright: ignore[reportPrivateUsage]
    assert await fake_redis.get(keys.turn_lock("u1")) == token
