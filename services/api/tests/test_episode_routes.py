"""/episodes/latest (spec 4.12). Fakes only: no database."""

from __future__ import annotations

from collections.abc import AsyncIterator

import pytest

from budbyte_api.auth.deps import current_user
from budbyte_api.graphs.state import EpisodeCard
from tests.memory_api_env import Harness, harness


@pytest.fixture
async def h() -> AsyncIterator[Harness]:
    async with harness() as env:
        yield env


async def test_401_without_a_session(h: Harness) -> None:
    del h.app.dependency_overrides[current_user]
    assert (await h.client.get("/episodes/latest")).status_code == 401


async def test_no_episode_is_null(h: Harness) -> None:
    r = await h.client.get("/episodes/latest")
    assert r.status_code == 200
    assert r.json() is None


async def test_card_maps_to_episode_out(h: Harness) -> None:
    card: EpisodeCard = {
        "id": "e1",
        "title": "Trip plan",
        "summary": "Planning Lisbon.",
        "open_threads": ["book flights"],
        "ended_at": "2026-12-01T12:00:00+00:00",
        "started_at": "2026-12-01T11:00:00+00:00",
        "channels": ["telegram", "web"],
    }
    h.memory.episodes.cards[h.user.id] = card
    r = await h.client.get("/episodes/latest")
    assert r.json() == {
        "id": "e1",
        "title": "Trip plan",
        "summary": "Planning Lisbon.",
        "open_threads": ["book flights"],
        "started_at": "2026-12-01T11:00:00+00:00",
        "ended_at": "2026-12-01T12:00:00+00:00",
        "channels": ["telegram", "web"],
    }
    assert h.memory.episodes.calls == [h.user.id]


async def test_other_users_episode_is_not_returned(h: Harness) -> None:
    h.memory.episodes.cards[h.other.id] = {
        "id": "e2", "title": "t", "summary": None, "open_threads": [], "ended_at": "x",
    }  # fmt: skip
    assert (await h.client.get("/episodes/latest")).json() is None


async def test_card_without_started_at_and_channels_is_nullable(h: Harness) -> None:
    h.memory.episodes.cards[h.user.id] = {
        "id": "e3", "title": "t", "summary": None, "open_threads": [],
        "ended_at": "2026-12-01T12:00:00+00:00",
    }  # fmt: skip
    body = (await h.client.get("/episodes/latest")).json()
    assert body["started_at"] is None
    assert body["channels"] == []
    assert body["summary"] is None


async def test_latest_is_rate_limited_to_20_per_minute(h: Harness) -> None:
    for _ in range(20):
        assert (await h.client.get("/episodes/latest")).status_code == 200
    assert (await h.client.get("/episodes/latest")).status_code == 429
    key = h.app.state.keys.auth_rate("episode", str(h.user.id))
    assert 0 < await h.app.state.redis.ttl(key) <= 60
