"""Promises in ordinary messages: added once, and shown on the Telegram reply with Undo."""

from __future__ import annotations

import json
from collections.abc import AsyncGenerator, Sequence
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Any, cast
from uuid import UUID, uuid4

import fakeredis
import pytest

from budbyte_api import worker
from budbyte_api.commitments.capture import FoundTodo, capture
from budbyte_api.commitments.service import CommitmentService
from budbyte_api.commitments.types import NewCommitment
from budbyte_api.memory.extract import Extraction
from budbyte_api.models import Commitment
from budbyte_api.redis_keys import RedisKeys
from budbyte_api.settings import Settings
from budbyte_api.telegram.client import TelegramError
from budbyte_api.telegram.commands import CommandContext
from budbyte_api.telegram.todo_notes import added_note, note_added, remember_reply

AT = datetime(2026, 1, 1, 10, 0, tzinfo=UTC)
USER = uuid4()


class Todos:
    """Like the store: the same title and time is the same to-do."""

    def __init__(self) -> None:
        self.rows: list[Commitment] = []

    async def add(self, user_id: UUID, new: NewCommitment, *, tz: str) -> tuple[Commitment, bool]:
        for row in self.rows:
            if (row.title, row.due_at) == (new.title, new.due_at):
                return row, False
        row = Commitment(
            id=uuid4(),
            title=new.title,
            due_at=new.due_at,
            due_kind=new.due_kind,
            source_message_id=new.source_message_id,
        )
        self.rows.append(row)
        return row, True


async def _capture(todos: Todos, message_id: str, *found: FoundTodo) -> list[Commitment]:
    return await capture(
        todos, USER, found, text="t", channel="telegram", message_id=message_id, at=AT, tz="UTC"
    )


async def test_capture_is_safe_to_rerun_and_quiet_about_known_todos() -> None:
    todos = Todos()
    item = FoundTodo(title="Get back to Leo", in_minutes=60)
    [row] = await _capture(todos, "m1", item)
    assert row.due_at == AT.replace(hour=11)  # counted from when it was said
    assert await _capture(todos, "m1", item) == [row]  # the retried job still shows its note
    assert await _capture(todos, "m2", item) == []  # said again: nothing new to announce
    assert len(todos.rows) == 1


class Tg:
    def __init__(self, fail: bool = False) -> None:
        self.fail, self.edits, self.sent = fail, list[Any](), list[Any]()

    async def edit_message_text(self, chat: int, msg: int, text: str, *, buttons: Any) -> None:
        if self.fail:
            raise TelegramError("too old")
        self.edits.append((chat, msg, text, buttons))

    async def send_message(self, chat: int, text: str, *, buttons: Any = None) -> None:
        self.sent.append((chat, text, buttons))


async def _note(tg: Tg, redis: Any, keys: RedisKeys, rows: Sequence[Commitment]) -> None:
    await note_added(cast(Any, tg), redis, keys, "b1", rows, AT, "UTC", zone_hint=False)


async def test_the_reply_is_edited_once_keeping_its_own_buttons(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys
) -> None:
    row = Commitment(id=uuid4(), title="Call Sam", due_at=AT.replace(day=2), due_kind="date")
    tg = Tg()
    await _note(tg, fake_redis, keys, [row])  # a web turn: no Telegram reply to edit
    await remember_reply(
        fake_redis,
        keys,
        "b1",
        chat_id=7,
        sent={"message_id": 9},
        text="Nice!",
        buttons=[[("Forget", "mem:x")]],
    )
    await _note(tg, fake_redis, keys, [row])
    await _note(tg, fake_redis, keys, [row])
    [(chat, message, text, buttons)] = tg.edits
    assert (chat, message) == (7, 9)
    assert text == "Nice!\n\n📌 Added to your to-dos: Call Sam · tomorrow"
    assert buttons[0] == [("Forget", "mem:x")]
    assert buttons[1][0] == ("Undo", f"todo:u:{row.id}")


async def test_a_long_reply_gets_the_note_as_its_own_message_and_errors_are_quiet(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys
) -> None:
    row = Commitment(id=uuid4(), title="Call Sam", due_kind="none")
    where: dict[str, Any] = {"chat_id": 7, "sent": {"message_id": 9}, "buttons": None}
    await remember_reply(fake_redis, keys, "b1", text="x" * 4090, **where)
    tg = Tg()
    await _note(tg, fake_redis, keys, [row])
    assert len(tg.sent) == 1
    await remember_reply(fake_redis, keys, "b1", text="ok", **where)
    await _note(Tg(fail=True), fake_redis, keys, [row])


def test_several_todos_and_an_assumed_zone() -> None:
    rows = [Commitment(id=uuid4(), title=t, due_kind="none") for t in ("A", "B")]
    note = added_note(rows, AT, "UTC", zone_hint=True)
    assert note.startswith("📌 Added to your to-dos:\n• A\n• B\n(times in UTC")


def test_a_todo_without_a_title_does_not_lose_the_memories() -> None:
    raw = {
        "memories": [{"kind": "fact", "content": "Allergic to nuts", "salience": 0.9}],
        "commitments": [{"title": None}, "junk", {"title": "Call Sam"}],
    }
    found = Extraction.model_validate(raw)
    assert [m.content for m in found.memories] == ["Allergic to nuts"]
    assert [t.title for t in found.commitments] == ["Call Sam"]
    assert Extraction.model_validate({"commitments": None}).commitments == []


@pytest.mark.parametrize("handled", [True, False])
async def test_the_ingest_job_adds_todos_unless_the_turn_did(
    settings: Settings,
    fake_redis: fakeredis.FakeAsyncRedis,
    keys: RedisKeys,
    monkeypatch: pytest.MonkeyPatch,
    handled: bool,
) -> None:
    todos, tg = Todos(), Tg()

    async def add(_self: Any, user: UUID, new: NewCommitment, *, tz: str) -> Any:
        return await todos.add(user, new, tz=tz)

    monkeypatch.setattr(CommitmentService, "add", add)

    @asynccontextmanager
    async def scope() -> AsyncGenerator[Any]:
        yield object()

    class Memory:
        async def backfill(self, _user: UUID, _limit: int = 0) -> int:
            return 0

        async def extract_and_store(self, _user: UUID, _text: str, **kw: Any) -> list[Any]:
            assert kw["at"] == AT  # "tomorrow" counts from when it was said
            if kw["on_todos"] is not None:
                await kw["on_todos"]([FoundTodo(title="Call Sam", date="2026-01-02")])
            return []

    class Chat:
        memory = Memory()

    ctx = CommandContext(
        tg=cast(Any, tg),
        redis=fake_redis,
        keys=keys,
        settings=settings,
        session_scope=cast(Any, scope),
    )
    await fake_redis.set(
        keys.tg_reply("b1"),
        json.dumps({"chat_id": 7, "message_id": 9, "text": "ok", "buttons": []}),
    )
    job: Any = {
        "type": "memory.ingest",
        "user_id": str(USER),
        "message_id": "m1",
        "reply_id": "b1",
        "text": "I'll call Sam tomorrow",
        "channel": "telegram",
        "trust": "trusted",
        "at": AT.isoformat(),
        "todos": not handled,
    }
    await worker.handle_job(job, ctx=ctx, chat=cast(Any, Chat()))
    assert len(todos.rows) == len(tg.edits) == (0 if handled else 1)
