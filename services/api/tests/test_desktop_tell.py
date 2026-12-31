"""Telling the user what became of a request: once, in the right place, and always."""

from __future__ import annotations

from datetime import timedelta
from typing import Any
from uuid import UUID, uuid4

import fakeredis
import pytest

from budbyte_api.desktop import presence, service, tell
from budbyte_api.desktop.service import Asked, DesktopService
from budbyte_api.models import DesktopAction
from budbyte_api.nudges import index
from budbyte_api.redis_keys import RedisKeys
from budbyte_api.telegram.client import TelegramRefusedError
from budbyte_protocol.actions import Lock
from tests.desktop_fakes import NOW, FakeStore

ME = uuid4()


class Out:
    """Telegram and the chat thread."""

    def __init__(self) -> None:
        self.calls: list[tuple[Any, ...]] = []
        self.turns: dict[str, str] = {}
        self.busy = False
        self.refuse_edit = False

    async def send_message(self, chat_id: int, text: str, *, buttons: Any = None) -> Any:
        self.calls.append(("send", chat_id, text))

    async def edit_message_text(
        self, chat_id: int, message_id: int, text: str, *, buttons: Any = None
    ) -> Any:
        if self.refuse_edit:
            raise TelegramRefusedError("message to edit not found")
        self.calls.append(("edit", chat_id, message_id, text))

    async def append_buddy_turn(
        self, user_id: str, *, turn_id: str, text: str, channel: str, at: Any
    ) -> None:
        if self.busy:
            raise RuntimeError("busy")
        self.turns[turn_id] = f"{channel}:{text}"


class World:
    def __init__(self, fake: FakeStore, redis: Any, keys: RedisKeys) -> None:
        self.store, self.redis, self.keys = fake, redis, keys
        self.out = Out()
        self.ctx = tell.TellContext(fake.scope, redis, keys, self.out, self.out, lambda: NOW)

    async def row(self, **kw: Any) -> DesktopAction:
        base: dict[str, Any] = {"channel": "telegram", "chat_id": 5}
        pc = self.store.pc(ME)
        return await self.store.create(
            None, ME, pc.id, action=Lock(), now=NOW, summary="Lock Desk PC", detail="d",
            reason="r", **{**base, **kw},
        )  # fmt: skip

    async def tell(self, row: DesktopAction, text: str = "Done", *, fresh: bool = False) -> None:
        await tell.tell(self.ctx, tell.job(row, text, fresh=fresh))


@pytest.fixture
def w(
    monkeypatch: pytest.MonkeyPatch, fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys
) -> World:
    fake = FakeStore()
    monkeypatch.setattr(tell, "store", fake)
    monkeypatch.setattr(service, "store", fake)
    monkeypatch.setattr(service.activity, "add", fake.add_activity)
    return World(fake, fake_redis, keys)


async def test_the_answer_replaces_the_question(w: World) -> None:
    row = await w.row()
    row.message_id = 77
    await w.tell(row)
    assert w.out.calls == [("edit", 5, 77, "Done")]
    assert list(w.out.turns.values()) == ["telegram:Done"]


async def test_without_a_question_it_is_a_new_message(w: World) -> None:
    await w.tell(await w.row())
    assert w.out.calls == [("send", 5, "Done")]


async def test_bad_news_later_is_a_new_message_so_the_phone_rings(w: World) -> None:
    row = await w.row()
    row.message_id = 77
    await w.tell(row, "It didn't run", fresh=True)
    assert w.out.calls == [("send", 5, "It didn't run")]


async def test_a_question_that_is_gone_is_no_reason_to_stay_silent(w: World) -> None:
    row = await w.row()
    row.message_id = 77
    w.out.refuse_edit = True
    await w.tell(row)
    assert w.out.calls == [("send", 5, "Done")]


async def test_on_the_web_it_is_a_chat_turn(w: World) -> None:
    await w.tell(await w.row(channel="web", chat_id=None))
    assert w.out.calls == []
    assert list(w.out.turns.values()) == ["web:Done"]


async def test_a_retry_finishes_without_a_second_message(w: World) -> None:
    row = await w.row()
    w.out.busy = True
    with pytest.raises(RuntimeError):
        await w.tell(row)
    w.out.busy = False
    await w.tell(row)
    assert len(w.out.calls) == 1
    assert len(w.out.turns) == 1


async def test_a_late_result_after_unknown_is_told_too(w: World) -> None:
    row = await w.row()
    row.status = "unknown"
    await w.tell(row, "I don't know")
    row.status = "done"
    await w.tell(row, "Done")
    assert [c[2] for c in w.out.calls] == ["I don't know", "Done"]
    assert len(w.out.turns) == 2


async def _due(w: World) -> dict[str, float]:
    return dict(await w.redis.zrange(w.keys.nudge_due(), 0, -1, withscores=True))


async def test_time_limits_are_on_the_due_index(w: World) -> None:
    pc = w.store.pc(ME)
    await presence.set_online(w.redis, w.keys, pc.id)
    now = [NOW]
    desk = DesktopService(w.store.scope, w.redis, w.keys, "all", lambda: now[0])
    user: Any = type("U", (), {"id": ME, "is_admin": False})()
    got = await desk.request(user, pc, Lock(), channel="telegram", reason="r", chat_id=5)
    assert isinstance(got, Asked)
    member = f"d:{ME}"
    assert await _due(w) == {member: (NOW + timedelta(minutes=10)).timestamp()}
    await desk.decide(ME, got.action.id, approve=True, always=False, via="telegram")
    assert await _due(w) == {member: (NOW + timedelta(seconds=60)).timestamp()}
    late = NOW + timedelta(seconds=61)
    assert await index.dispatch_due(w.redis, w.keys, now=late.timestamp()) == 1
    assert await _due(w) == {}
    raw: list[str] = await w.redis.lrange(w.keys.queue("nudge"), 0, -1)
    assert '"desktop.overdue"' in raw[0]

    second = await desk.request(user, pc, Lock(), channel="telegram", reason="r", chat_id=5)
    assert isinstance(second, Asked)
    now[0] = late
    (closed,) = await desk.overdue(ME)
    assert closed.id == got.action.id
    assert await _due(w) == {member: (NOW + timedelta(minutes=10)).timestamp()}
    told: list[str] = await w.redis.lrange(w.keys.queue("interactive"), 0, -1)
    assert len(told) == 1
    assert "didn't run" in told[0].replace("\\u2019", "'")
    assert '"fresh": true' in told[0] or '"fresh":true' in told[0]


async def test_nothing_is_told_about_a_deleted_request(w: World) -> None:
    row = await w.row()
    w.store.rows.clear()
    await w.tell(row)
    assert (w.out.calls, w.out.turns) == ([], {})


def test_a_job_names_its_user() -> None:
    row = DesktopAction(id=uuid4(), user_id=ME, status="done")
    assert UUID(str(tell.job(row, "x")["user_id"])) == ME
