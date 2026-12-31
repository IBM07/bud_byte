"""What happens to a request for a PC: started, asked about, or refused."""

from __future__ import annotations

from datetime import datetime, timedelta
from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

import fakeredis
import pytest

from budbyte_api.desktop import presence, replies, service
from budbyte_api.desktop.service import Asked, DesktopService, Refused, Started
from budbyte_api.models import Device
from budbyte_api.redis_keys import RedisKeys
from budbyte_protocol.actions import Action, FindFile, Lock, Media, OpenApp, OpenSite, Volume
from budbyte_protocol.messages import Result
from tests.desktop_fakes import NOW, FakeStore

ME: Any = SimpleNamespace(id=uuid4(), is_admin=True)


class Desk:
    """The service, its fake database, and a clock to move."""

    def __init__(self, fake: FakeStore, redis: Any, keys: RedisKeys) -> None:
        self.store = fake
        self.redis = redis
        self.keys = keys
        self.time: datetime = NOW
        self.service = DesktopService(fake.scope, redis, keys, "admin", lambda: self.time)
        self.pc: Device = fake.pc(ME.id)
        self.woken: list[UUID] = []

    async def ask(self, action: Action, pc: Device | None = None, **kw: Any) -> Any:
        base: dict[str, Any] = {"channel": "telegram", "reason": "lock my pc", "chat_id": 5}
        return await self.service.request(ME, pc or self.pc, action, **{**base, **kw})

    async def decide(self, aid: UUID, *, approve: bool = True, always: bool = False) -> Any:
        return await self.service.decide(ME.id, aid, approve=approve, always=always, via="telegram")


@pytest.fixture
async def desk(
    monkeypatch: pytest.MonkeyPatch, fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys
) -> Desk:
    fake = FakeStore()
    monkeypatch.setattr(service, "store", fake)
    monkeypatch.setattr(service.activity, "add", fake.add_activity)
    d = Desk(fake, fake_redis, keys)

    async def wake(_redis: Any, _keys: RedisKeys, device_id: UUID) -> None:
        assert fake.committed, "woken before the change could be read"
        d.woken.append(device_id)

    monkeypatch.setattr(service.presence, "wake", wake)
    await presence.set_online(fake_redis, keys, d.pc.id)
    return d


async def test_looking_starts_at_once(desk: Desk) -> None:
    got = await desk.ask(FindFile(query="invoice"))
    assert isinstance(got, Started)
    assert got.action.status == "approved"
    assert desk.woken == [desk.pc.id]


async def test_doing_asks_first(desk: Desk) -> None:
    got = await desk.ask(Lock())
    assert isinstance(got, Asked)
    assert got.action.status == "pending"
    assert "Desk PC" in got.text
    assert desk.woken == []
    decision = await desk.decide(got.action.id)
    assert decision.status == "approved"
    assert desk.woken == [desk.pc.id]


async def test_a_second_tap_starts_nothing(desk: Desk) -> None:
    got = await desk.ask(Lock())
    await desk.decide(got.action.id)
    again = await desk.decide(got.action.id)
    assert again.status == "already"
    assert desk.woken == [desk.pc.id]
    assert (await desk.decide(got.action.id, approve=False)).status == "already"
    assert desk.store.rows[got.action.id].status == "approved"


async def test_always_allow_covers_exactly_that(desk: Desk) -> None:
    got = await desk.ask(OpenApp(name="Spotify"))
    await desk.decide(got.action.id, always=True)
    assert isinstance(await desk.ask(OpenApp(name="Spotify")), Started)
    assert isinstance(await desk.ask(OpenApp(name="Word")), Asked)
    assert isinstance(await desk.ask(OpenSite(name="Spotify")), Asked)
    other = desk.store.pc(ME.id, "Laptop")
    await presence.set_online(desk.redis, desk.keys, other.id)
    assert isinstance(await desk.ask(OpenApp(name="Spotify"), other), Asked)


async def test_always_mute_is_not_always_full_volume(desk: Desk) -> None:
    for action in (Volume(op="mute"), Media(op="next")):
        got = await desk.ask(action)
        await desk.decide(got.action.id, always=True)
        assert isinstance(await desk.ask(action), Started)
    assert isinstance(await desk.ask(Volume(op="set", level=100)), Asked)
    assert isinstance(await desk.ask(Volume(op="unmute")), Asked)
    assert isinstance(await desk.ask(Media(op="play_pause")), Asked)
    names = {replies.grant_name(g) for g in await desk.store.always_allowed(None, ME.id)}
    assert names == {"mute", "next track"}


@pytest.mark.parametrize(
    ("data", "text"),
    [
        ({"files": [], "more": True}, "ran out of time"),
        ({"files": [], "unread": ["USB", "Work"]}, "couldn't read all of USB and Work"),
        ({"files": []}, "no such file"),
    ],
)
def test_no_such_file_is_only_said_after_a_full_search(data: dict[str, Any], text: str) -> None:
    row: Any = SimpleNamespace(kind="find_file", summary="Look for a file on Desk PC")
    said = replies.result(row, "Desk PC", Result(order_id=uuid4(), ok=True, code="ok", data=data))
    assert text in said
    assert ("no such file" in said) == (text == "no such file")


async def test_always_is_ignored_above_low_risk(desk: Desk) -> None:
    got = await desk.ask(Lock())
    desk.store.rows[got.action.id].tier = 2
    assert (await desk.decide(got.action.id, always=True)).status == "approved"
    assert desk.store.grants == set()


async def test_a_no_with_always_grants_nothing(desk: Desk) -> None:
    got = await desk.ask(Lock())
    decision = await desk.decide(got.action.id, approve=False, always=True)
    assert decision.status == "denied"
    assert desk.store.grants == set()
    assert desk.woken == []
    (entry,) = desk.store.log
    assert (entry["kind"], entry["outcome"], entry["tier"]) == ("approval", "denied", 1)


@pytest.mark.parametrize(
    ("field", "value", "code"),
    [("paused", True, "paused"), ("revoked_at", NOW, "removed"), ("user_id", uuid4(), "removed")],
)
async def test_refused_before_asking(desk: Desk, field: str, value: Any, code: str) -> None:
    setattr(desk.pc, field, value)
    got = await desk.ask(Lock())
    assert isinstance(got, Refused)
    assert got.code == code
    assert desk.store.rows == {}


async def test_an_offline_pc_is_refused_before_asking(desk: Desk) -> None:
    await presence.set_offline(desk.redis, desk.keys, desk.pc.id)
    got = await desk.ask(Lock())
    assert isinstance(got, Refused)
    assert got.code == "offline"
    assert "Desk PC" in got.text
    assert desk.store.rows == {}


async def test_only_the_admin_while_access_is_admin(desk: Desk) -> None:
    guest: Any = SimpleNamespace(id=ME.id, is_admin=False)
    ask: dict[str, Any] = {"channel": "web", "reason": "x", "chat_id": None}
    got = await desk.service.request(guest, desk.pc, Lock(), **ask)
    assert isinstance(got, Refused)
    assert got.code == "not_available"
    beta = DesktopService(desk.store.scope, desk.redis, desk.keys, "all", lambda: NOW)
    assert isinstance(await beta.request(guest, desk.pc, Lock(), **ask), Asked)


async def test_the_61st_action_in_an_hour_is_refused(desk: Desk) -> None:
    for _ in range(60):
        assert isinstance(await desk.ask(FindFile(query="a")), Started)
    got = await desk.ask(FindFile(query="a"))
    assert isinstance(got, Refused)
    assert got.code == "too_many"
    assert len(desk.store.rows) == 60


async def test_approving_while_offline_keeps_the_question(desk: Desk) -> None:
    got = await desk.ask(Lock())
    await presence.set_offline(desk.redis, desk.keys, desk.pc.id)
    assert (await desk.decide(got.action.id)).status == "offline"
    assert desk.store.rows[got.action.id].status == "pending"
    await presence.set_online(desk.redis, desk.keys, desk.pc.id)
    assert (await desk.decide(got.action.id)).status == "approved"


async def test_an_answer_after_ten_minutes_runs_nothing(desk: Desk) -> None:
    got = await desk.ask(Lock())
    desk.time = NOW + timedelta(minutes=10)
    decision = await desk.decide(got.action.id)
    assert decision.status == "expired"
    assert desk.woken == []


async def test_somebody_elses_question_does_not_exist(desk: Desk) -> None:
    got = await desk.ask(Lock())
    decision = await desk.service.decide(
        uuid4(), got.action.id, approve=True, always=True, via="web"
    )
    assert (decision.status, decision.action) == ("gone", None)
    assert desk.store.rows[got.action.id].status == "pending"


async def test_an_order_nobody_picked_up_did_not_run(desk: Desk) -> None:
    got = await desk.ask(Lock())
    await desk.decide(got.action.id)
    desk.time = NOW + timedelta(seconds=59)
    assert await desk.service.overdue(ME.id) == []
    desk.time = NOW + timedelta(seconds=60)
    (closed,) = await desk.service.overdue(ME.id)
    assert closed.status == "expired"
    assert "didn't run" in replies.overdue(closed)
    assert desk.store.log[-1]["outcome"] == "expired"


async def test_a_redis_error_does_not_swallow_the_bad_news(
    desk: Desk, monkeypatch: pytest.MonkeyPatch
) -> None:
    got = await desk.ask(Lock())
    await desk.decide(got.action.id)
    desk.time = NOW + timedelta(seconds=61)

    async def broken(*_a: Any, **_kw: Any) -> None:
        raise ConnectionError("away")

    with monkeypatch.context() as m:
        m.setattr(service.tell, "later", broken)
        with pytest.raises(ConnectionError):
            await desk.service.overdue(ME.id)
    assert [r.id for r in await desk.service.overdue(ME.id)] == [got.action.id]
    assert await desk.redis.llen(desk.keys.queue("interactive")) == 1


async def test_a_pc_that_never_answered_is_reported_after_90_seconds(desk: Desk) -> None:
    got = await desk.ask(Lock())
    await desk.decide(got.action.id)
    await desk.store.move(None, got.action.id, user_id=ME.id, to="sent", now=NOW)
    desk.time = NOW + timedelta(seconds=89)
    assert await desk.service.overdue(ME.id) == []
    desk.time = NOW + timedelta(seconds=90)
    (closed,) = await desk.service.overdue(ME.id)
    assert (closed.status, closed.result_code) == ("unknown", "no_answer")
    assert "didn't answer, so it may not have run" in replies.overdue(closed)


async def test_a_silent_pc_is_not_called_done(desk: Desk) -> None:
    got = await desk.ask(Lock())
    await desk.decide(got.action.id)
    await desk.store.move(None, got.action.id, user_id=ME.id, to="sent", now=NOW)
    await desk.store.move(None, got.action.id, user_id=ME.id, to="running", now=NOW)
    desk.time = NOW + timedelta(minutes=9)
    assert await desk.service.overdue(ME.id) == []
    desk.time = NOW + timedelta(minutes=10)
    (closed,) = await desk.service.overdue(ME.id)
    assert closed.status == "unknown"
    assert "don't know" in replies.overdue(closed)
    assert desk.store.log[-1]["outcome"] is None


async def test_pause_and_removal_reach_the_pc(desk: Desk) -> None:
    assert (await desk.service.set_paused(ME.id, desk.pc.id, True)) is desk.pc
    assert await desk.service.remove(ME.id, desk.pc.id)
    assert desk.woken == [desk.pc.id, desk.pc.id]
    assert await desk.service.set_paused(uuid4(), desk.pc.id, False) is None
    assert not await desk.service.remove(ME.id, desk.pc.id)
    assert len(desk.woken) == 2
    assert await presence.online(desk.redis, desk.keys, [desk.pc.id]) == set()


@pytest.mark.parametrize(
    ("action", "summary"),
    [
        (Lock(), "Lock Desk PC"),
        (Volume(op="mute"), "Mute Desk PC"),
        (Volume(op="set", level=40), "Set the volume on Desk PC to 40%"),
        (OpenApp(name="चालान"), "Open चालान on Desk PC"),
        (FindFile(query="salary"), "Look for a file on Desk PC"),
    ],
)
def test_summaries_are_plain(action: Action, summary: str) -> None:
    assert replies.summary(action, "Desk PC") == summary
