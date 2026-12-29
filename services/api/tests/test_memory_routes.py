"""/memories API (spec 4.12). Fakes only: no database."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from uuid import uuid4

import pytest

from budbyte_api.auth.deps import current_user
from budbyte_api.redis_keys import RedisKeys
from tests.memory_api_env import Harness, harness


@pytest.fixture
async def h() -> AsyncIterator[Harness]:
    async with harness() as env:
        yield env


async def test_401_without_a_session(h: Harness) -> None:
    del h.app.dependency_overrides[current_user]
    mid = uuid4()
    for method, path in [
        ("GET", "/memories"),
        ("GET", "/memories/search?q=a"),
        ("POST", "/memories"),
        ("PATCH", f"/memories/{mid}"),
        ("DELETE", f"/memories/{mid}"),
    ]:
        r = await h.client.request(method, path, json={"content": "x", "kind": "fact"})
        assert r.status_code == 401, (method, path)


async def test_bad_origin_is_403_on_mutations(h: Harness) -> None:
    mid = uuid4()
    bad = {"Origin": "https://evil.test"}
    for method, path in [
        ("POST", "/memories"),
        ("PATCH", f"/memories/{mid}"),
        ("DELETE", f"/memories/{mid}"),
    ]:
        r = await h.client.request(method, path, json={"content": "x", "kind": "fact"}, headers=bad)
        assert r.status_code == 403, (method, path)


async def test_create_returns_201_with_the_public_shape(h: Harness) -> None:
    r = await h.client.post(
        "/memories", json={"content": "I take the 8am bus", "kind": "routine"}, headers=h.hdr()
    )
    assert r.status_code == 201
    body = r.json()
    assert body["content"] == "I take the 8am bus"
    assert body["kind"] == "routine"
    assert set(body) == {
        "id", "kind", "content", "source", "trust", "strength", "pinned", "created_at",
        "last_recalled_at",
    }  # fmt: skip
    assert body["source"] == "web"
    assert body["trust"] == "trusted"


@pytest.mark.parametrize(
    "body",
    [
        {"content": "", "kind": "fact"},
        {"content": "x" * 301, "kind": "fact"},
        {"content": "ok", "kind": "nonsense"},
        {"content": "ok"},
        {"content": "   ", "kind": "fact"},
    ],
)
async def test_create_validation_is_422(h: Harness, body: dict[str, str]) -> None:
    r = await h.client.post("/memories", json=body, headers=h.hdr())
    assert r.status_code == 422


async def test_list_is_scoped_to_the_user(h: Harness) -> None:
    mine = h.memory.seed(h.user.id, "mine")
    h.memory.seed(h.other.id, "theirs")
    r = await h.client.get("/memories")
    assert [m["id"] for m in r.json()["items"]] == [str(mine.id)]
    assert r.json()["next_cursor"] is None


async def test_cursor_round_trip(h: Harness) -> None:
    ids = [h.memory.seed(h.user.id, f"m{i}", created_offset=i).id for i in range(5)]
    first = (await h.client.get("/memories?limit=2")).json()
    assert [m["id"] for m in first["items"]] == [str(i) for i in (ids[4], ids[3])]
    assert first["next_cursor"]
    second = (await h.client.get(f"/memories?limit=2&cursor={first['next_cursor']}")).json()
    assert [m["id"] for m in second["items"]] == [str(i) for i in (ids[2], ids[1])]
    third = (await h.client.get(f"/memories?limit=2&cursor={second['next_cursor']}")).json()
    assert [m["id"] for m in third["items"]] == [str(ids[0])]
    assert third["next_cursor"] is None


async def test_list_validation(h: Harness) -> None:
    assert (await h.client.get("/memories?limit=0")).status_code == 422
    assert (await h.client.get("/memories?limit=501")).status_code == 422
    assert (await h.client.get("/memories?kind=bogus")).status_code == 422
    assert (await h.client.get("/memories?cursor=garbage")).status_code == 422


async def test_search_returns_scored_items_and_does_not_touch(h: Harness) -> None:
    h.memory.seed(h.user.id, "I like green tea")
    h.memory.seed(h.other.id, "green tea too")
    r = await h.client.get("/memories/search?q=green&k=5")
    assert r.status_code == 200
    [item] = r.json()
    assert item["content"] == "I like green tea"
    assert item["score"] == pytest.approx(0.9)
    assert h.memory.recalls[-1]["touch"] is False
    assert h.memory.recalls[-1]["k"] == 5


async def test_search_validation(h: Harness) -> None:
    assert (await h.client.get("/memories/search")).status_code == 422
    assert (await h.client.get("/memories/search?q=")).status_code == 422
    assert (await h.client.get(f"/memories/search?q={'x' * 501}")).status_code == 422
    assert (await h.client.get("/memories/search?q=a&k=21")).status_code == 422
    assert (await h.client.get("/memories/search?q=a&k=0")).status_code == 422


async def test_patch_updates_and_requires_a_field(h: Harness) -> None:
    m = h.memory.seed(h.user.id, "old")
    ok = await h.client.patch(f"/memories/{m.id}", json={"pinned": True}, headers=h.hdr())
    assert ok.status_code == 200
    assert ok.json()["pinned"] is True
    edited = await h.client.patch(
        f"/memories/{m.id}", json={"content": "new", "kind": "place"}, headers=h.hdr()
    )
    assert edited.json()["content"] == "new"
    assert edited.json()["kind"] == "place"
    empty = await h.client.patch(f"/memories/{m.id}", json={}, headers=h.hdr())
    assert empty.status_code == 422
    too_long = await h.client.patch(
        f"/memories/{m.id}", json={"content": "x" * 301}, headers=h.hdr()
    )
    assert too_long.status_code == 422
    blank = await h.client.patch(f"/memories/{m.id}", json={"content": "  "}, headers=h.hdr())
    assert blank.status_code == 422


async def test_patch_duplicate_is_409(h: Harness) -> None:
    h.memory.seed(h.user.id, "same")
    m = h.memory.seed(h.user.id, "other")
    r = await h.client.patch(f"/memories/{m.id}", json={"content": "same"}, headers=h.hdr())
    assert r.status_code == 409
    assert r.json() == {"error": "duplicate"}


async def test_cross_user_patch_and_delete_are_404(h: Harness) -> None:
    theirs = h.memory.seed(h.other.id, "secret")
    patch = await h.client.patch(f"/memories/{theirs.id}", json={"pinned": True}, headers=h.hdr())
    assert patch.status_code == 404
    delete = await h.client.delete(f"/memories/{theirs.id}", headers=h.hdr())
    assert delete.status_code == 404
    assert theirs.id in h.memory.rows[h.other.id]
    assert (
        await h.client.patch(f"/memories/{uuid4()}", json={"pinned": True}, headers=h.hdr())
    ).status_code == 404


async def test_delete_is_204_then_gone(h: Harness) -> None:
    m = h.memory.seed(h.user.id, "bye")
    assert (await h.client.delete(f"/memories/{m.id}", headers=h.hdr())).status_code == 204
    assert (await h.client.delete(f"/memories/{m.id}", headers=h.hdr())).status_code == 404


async def test_bad_id_is_422(h: Harness) -> None:
    assert (await h.client.delete("/memories/not-a-uuid", headers=h.hdr())).status_code == 422


async def test_mutations_are_rate_limited_per_user(h: Harness) -> None:
    for _ in range(60):
        r = await h.client.post("/memories", json={"content": "x", "kind": "fact"}, headers=h.hdr())
        assert r.status_code == 201
    assert (
        await h.client.post("/memories", json={"content": "x", "kind": "fact"}, headers=h.hdr())
    ).status_code == 429
    # The limit is shared across every memory mutation, and per user.
    m = h.memory.seed(h.user.id, "y")
    assert (await h.client.delete(f"/memories/{m.id}", headers=h.hdr())).status_code == 429
    h.current = h.other
    ok = await h.client.post("/memories", json={"content": "x", "kind": "fact"}, headers=h.hdr())
    assert ok.status_code == 201
    h.current = h.user
    assert (await h.client.get("/memories")).status_code == 200  # reads are not limited


async def test_503_when_memory_is_not_configured(h: Harness) -> None:
    h.app.state.memory = None
    assert (await h.client.get("/memories")).status_code == 503


async def test_bad_cursor_is_rejected_before_the_service_is_called(h: Harness) -> None:
    assert (await h.client.get("/memories?cursor=garbage")).status_code == 422
    assert h.memory.list_calls == []


async def test_a_value_error_inside_the_service_is_not_reported_as_a_cursor_problem(
    h: Harness,
) -> None:
    h.memory.list_error = ValueError("db exploded")
    h.memory.seed(h.user.id, "x")
    with pytest.raises(ValueError, match="db exploded"):
        await h.client.get("/memories")


async def test_write_limit_window_is_one_minute_and_resets(h: Harness) -> None:
    body = {"content": "x", "kind": "fact"}
    for _ in range(60):
        assert (await h.client.post("/memories", json=body, headers=h.hdr())).status_code == 201
    key = h.app.state.keys.auth_rate("memwrite", str(h.user.id))
    ttl = await h.app.state.redis.ttl(key)
    assert 0 < ttl <= 60
    assert (await h.client.post("/memories", json=body, headers=h.hdr())).status_code == 429
    await h.app.state.redis.delete(key)  # what the window expiring does, without waiting
    assert (await h.client.post("/memories", json=body, headers=h.hdr())).status_code == 201


async def test_search_is_rate_limited_to_30_per_minute(h: Harness) -> None:
    for _ in range(30):
        assert (await h.client.get("/memories/search?q=tea")).status_code == 200
    r = await h.client.get("/memories/search?q=tea")
    assert r.status_code == 429
    key = h.app.state.keys.auth_rate("memsearch", str(h.user.id))
    assert 0 < await h.app.state.redis.ttl(key) <= 60


async def test_auth_rate_windows_keep_their_default(h: Harness) -> None:
    from budbyte_api.auth.rate import RATE_WINDOW_SECONDS

    assert RATE_WINDOW_SECONDS == 600


async def test_delete_hides_the_old_chat_and_waits_for_a_running_reply(
    h: Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    m = h.memory.seed(h.user.id, "x")
    lock = RedisKeys(h.app.state.settings.redis_key_prefix).turn_lock(str(h.user.id))
    await h.app.state.redis.set(lock, "a reply")
    monkeypatch.setattr("budbyte_api.chat.service.HIDE_WAIT_S", 0.0)
    busy = await h.client.delete(f"/memories/{m.id}", headers=h.hdr())
    assert (busy.status_code, busy.json()) == (409, {"error": "busy"})
    assert m.id in h.memory.rows[h.user.id]
    # The page is closing, so nobody can try again: the worker does it.
    left = await h.client.delete(f"/memories/{m.id}?later=true", headers=h.hdr())
    assert left.status_code == 202
    [raw] = await h.app.state.redis.lrange(h.app.state.keys.queue("interactive"), 0, -1)
    job = json.loads(raw)
    assert (job["type"], job["user_id"], job["id"]) == (
        "memory.forget",
        str(h.user.id),
        str(m.id),
    )
    await h.app.state.redis.delete(lock)
    assert (await h.client.delete(f"/memories/{m.id}", headers=h.hdr())).status_code == 204
    assert h.memory.episodes.dropped == [h.user.id]
