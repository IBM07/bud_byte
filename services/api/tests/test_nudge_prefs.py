from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any, cast
from uuid import UUID, uuid4

import fakeredis
import httpx
import pytest
from asgi_lifespan import LifespanManager

from budbyte_api.auth.deps import current_user
from budbyte_api.commitments.store import rebased
from budbyte_api.deps import get_db
from budbyte_api.main import create_app
from budbyte_api.nudges import changes
from budbyte_api.nudges import prefs as np
from budbyte_api.nudges.prefs import NudgePrefs, next_checkin
from budbyte_api.redis_keys import RedisKeys
from budbyte_api.settings import Settings
from budbyte_api.timezones import find_timezone

USER = SimpleNamespace(id=uuid4(), timezone="Asia/Dubai")


@pytest.fixture
def released() -> list[Any]:
    """From when on held nudges were decided again, per save that asked for it."""
    return []


@pytest.fixture
async def client(
    settings: Settings,
    fake_redis: fakeredis.FakeAsyncRedis,
    monkeypatch: pytest.MonkeyPatch,
    released: list[Any],
) -> AsyncIterator[httpx.AsyncClient]:
    saved: dict[UUID, NudgePrefs] = {}

    async def load(_db: Any, user_id: UUID) -> NudgePrefs:
        return saved.get(user_id, NudgePrefs())

    async def save(
        _db: Any, user_id: UUID, prefs: NudgePrefs, *, tz: str, now: datetime
    ) -> datetime | None:
        assert tz == "Asia/Dubai"
        saved[user_id] = prefs
        return next_checkin(prefs, now, tz)

    async def release_held(_db: Any, _uid: UUID, **kw: Any) -> list[Any]:
        released.append(kw["missed_since"])
        return []

    monkeypatch.setattr("budbyte_api.commitments.store.release_held", release_held)
    monkeypatch.setattr(np, "load", load)
    monkeypatch.setattr(np, "save", save)
    app = create_app(settings, redis=fake_redis)

    async def fake_db() -> AsyncIterator[object]:
        yield object()

    app.dependency_overrides[get_db] = fake_db
    app.dependency_overrides[current_user] = lambda: USER
    async with LifespanManager(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
            yield c


async def test_saving_schedules_the_checkin_and_turning_it_off_removes_it(
    client: httpx.AsyncClient,
    fake_redis: fakeredis.FakeAsyncRedis,
    keys: RedisKeys,
    released: list[Any],
) -> None:
    await client.put("/settings/nudges", json={})
    assert released == []
    assert await cast(Any, fake_redis).zrange(keys.nudge_due(), 0, -1) == [f"k:{USER.id}"]
    await client.put("/settings/nudges", json={"checkin_enabled": False})
    assert await cast(Any, fake_redis).zrange(keys.nudge_due(), 0, -1) == []
    assert [since is not None for since in released] == [True]  # what the check-in would have said


async def test_defaults_then_save(client: httpx.AsyncClient) -> None:
    first = await client.get("/settings/nudges")
    assert first.json() == {
        "quiet_start": "22:00",
        "quiet_end": "08:00",
        "tone": "gentle",
        "channel": "telegram",
        "max_per_day": 8,
        "checkin_enabled": True,
        "checkin_time": "08:30",
        "paused_until": None,
    }
    body = {**first.json(), "tone": "playful", "channel": "web", "checkin_time": "07:15"}
    assert (await client.put("/settings/nudges", json=body)).status_code == 200
    assert (await client.get("/settings/nudges")).json() == body


@pytest.mark.parametrize(
    "bad",
    [
        {"channel": "desktop"},  # no desktop app before Phase 6
        {"tone": "rude"},
        {"quiet_start": "24:00"},
        {"checkin_time": "8:30"},
        {"max_per_day": 0},
        {"max_per_day": 21},
        {"paused_until": "2026-12-30T10:00:00"},  # no time zone
        {"nope": 1},
    ],
)
async def test_bad_settings_are_rejected(client: httpx.AsyncClient, bad: dict[str, Any]) -> None:
    assert (await client.put("/settings/nudges", json=bad)).status_code == 422


@pytest.mark.parametrize(
    ("old_days", "new_days", "checkin", "again"),
    [
        (7, 1, False, True),  # ends sooner: what it held must not wait for the old end
        (1, 7, False, False),
        (7, 1, True, False),  # with check-ins on, a pause holds nothing back
        (1, None, False, True),
        (None, 1, False, False),
    ],
)
def test_when_a_changed_pause_decides_held_nudges_again(
    old_days: int | None, new_days: int | None, checkin: bool, again: bool
) -> None:
    now = datetime(2026, 1, 1, 12, tzinfo=UTC)

    def paused(days: int | None) -> NudgePrefs:
        until = None if days is None else now + timedelta(days=days)
        return NudgePrefs(paused_until=until, checkin_enabled=checkin)

    assert changes.holds_less(paused(old_days), paused(new_days), now) is again


def test_what_was_left_to_the_checkin_is_decided_again() -> None:
    now = datetime(2026, 1, 1, 12, tzinfo=UTC)
    midnight = now + timedelta(hours=12)
    on, off = NudgePrefs(), NudgePrefs(checkin_enabled=False)
    paused = NudgePrefs(paused_until=midnight)
    quiet = NudgePrefs(paused_until=midnight, checkin_enabled=False)
    assert changes.missed_since(on, off, now) == now - timedelta(days=2)
    assert changes.missed_since(paused, quiet, now) == now - timedelta(days=2)  # still paused
    assert changes.missed_since(paused, on, now) == midnight - timedelta(days=1)
    for old, new in [(on, on), (off, on), (on, paused), (off, quiet)]:
        assert changes.missed_since(old, new, now) is None


def test_next_checkin_is_local_and_can_be_off() -> None:
    now = datetime(2026, 12, 28, 5, 0, tzinfo=UTC)  # 09:00 in Dubai, after today's 08:30
    assert next_checkin(NudgePrefs(), now, "Asia/Dubai") == datetime(
        2026, 12, 29, 4, 30, tzinfo=UTC
    )
    assert next_checkin(NudgePrefs(checkin_enabled=False), now, "Asia/Dubai") is None


@pytest.mark.parametrize("new", ["America/New_York", "Asia/Dubai", "Pacific/Auckland"])
def test_a_date_only_todo_keeps_its_date_when_the_zone_changes(new: str) -> None:
    from zoneinfo import ZoneInfo

    due = datetime(2026, 12, 30, tzinfo=UTC)
    moved = rebased(due, "UTC", new)
    local = moved.astimezone(ZoneInfo(new))
    assert (local.date().isoformat(), local.hour) == ("2026-12-30", 0)
    assert rebased(moved, new, "UTC") == due


@pytest.mark.parametrize(
    ("typed", "zone"),
    [
        ("London", "Europe/London"),
        ("  new   york ", "America/New_York"),
        ("asia/dubai", "Asia/Dubai"),
        ("India", "Asia/Kolkata"),
        ("UK", "Europe/London"),
        ("utc", "UTC"),
        ("gmt", "UTC"),
        ("Atlantis", None),
        ("", None),
        ("../etc/passwd", None),
    ],
)
def test_find_timezone(typed: str, zone: str | None) -> None:
    assert find_timezone(typed) == zone


def test_every_alias_is_a_real_zone() -> None:
    from budbyte_api import timezones

    aliases: dict[str, str] = timezones._ALIASES  # pyright: ignore[reportPrivateUsage]
    assert all(timezones.is_timezone(z) for z in aliases.values())
