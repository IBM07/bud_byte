"""Nudges, check-ins and buttons end to end: real Postgres, fake Redis, fake Telegram.

Runs in CI; skipped without BUDBYTE_TEST_DATABASE_URL."""

from __future__ import annotations

import os
import uuid
from collections.abc import AsyncGenerator, AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import fakeredis
import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from budbyte_api.chat.service import TurnBusy
from budbyte_api.commitments import store
from budbyte_api.commitments.service import CommitmentService
from budbyte_api.commitments.types import NewCommitment, RepeatRule
from budbyte_api.db import make_engine, session_factory
from budbyte_api.migrate import run_migrations
from budbyte_api.models import Activity, Commitment
from budbyte_api.nudges import changes, index, prefs
from budbyte_api.nudges.fire import FireContext, fire_checkin, fire_nudge
from budbyte_api.nudges.prefs import NudgePrefs
from budbyte_api.redis_keys import RedisKeys
from budbyte_api.settings import Settings
from budbyte_api.telegram.client import TelegramError, TelegramRefusedError
from budbyte_api.telegram.commands import CommandContext, handle_callback, handle_command
from budbyte_api.telegram.todo_buttons import answer_press, checkin_buttons, nudge_buttons

DB_URL = os.environ.get("BUDBYTE_TEST_DATABASE_URL")
pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not DB_URL, reason="integration env not configured"),
]
NOW = datetime(2026, 12, 28, 12, 0, tzinfo=UTC)  # a Monday
DUE = NOW + timedelta(hours=2)


@dataclass
class World:
    engine: AsyncEngine
    user: UUID
    other: UUID
    tg_id: int
    now: datetime = NOW
    redis: Any = field(default_factory=lambda: fakeredis.FakeAsyncRedis(decode_responses=True))
    keys: RedisKeys = field(default_factory=lambda: RedisKeys("t:"))
    sent: list[tuple[int, str, Any]] = field(default_factory=list[tuple[int, str, Any]])
    turns: dict[str, tuple[str, str]] = field(default_factory=dict[str, tuple[str, str]])
    fail_send: int = 0
    blocked: bool = False
    busy: int = 0

    # Fake Telegram and fake thread.
    async def send_message(self, chat_id: int, text: str, *, buttons: Any = None) -> None:
        if self.blocked:
            raise TelegramRefusedError("bot was blocked by the user")
        if self.fail_send:
            self.fail_send -= 1
            raise TelegramError("down")
        self.sent.append((chat_id, text, buttons))

    async def append_buddy_turn(
        self, user_id: str, *, turn_id: str, text: str, channel: str, at: datetime
    ) -> None:
        assert user_id == str(self.user)
        if self.busy:
            self.busy -= 1
            raise TurnBusy
        self.turns[turn_id] = (text, channel)

    @asynccontextmanager
    async def scope(self) -> AsyncGenerator[AsyncSession]:
        async with session_factory(self.engine)() as db, db.begin():
            yield db

    @property
    def service(self) -> CommitmentService:
        return CommitmentService(self.scope, self.redis, self.keys, lambda: self.now)

    async def add(self, title: str = "Call Sam", due: datetime | None = DUE, **kw: Any) -> UUID:
        kind = kw.pop("kind", "datetime" if due else "none")
        new = NewCommitment(title, "telegram", "explicit", due_at=due, due_kind=kind, **kw)
        return (await self.service.add(self.user, new, tz="UTC"))[0].id

    async def save(self, **changes: Any) -> None:
        async with self.scope() as db:
            at = await prefs.save(db, self.user, NudgePrefs(**changes), tz="UTC", now=self.now)
        await index.set_checkin(self.redis, self.keys, self.user, at)

    async def tick(self, at: datetime, *, only: str | None = None) -> list[dict[str, Any]]:
        """Move the clock, dispatch, and run what came out like the worker does."""
        import json

        self.now = at
        await index.dispatch_due(self.redis, self.keys, now=at.timestamp())
        jobs: list[dict[str, Any]] = []
        while (raw := await self.redis.lpop(self.keys.queue("nudge"))) is not None:
            jobs.append(json.loads(raw))
        for job in jobs:
            if only is None or job["type"] == only:
                await self.run(job)
        return jobs

    async def run(self, job: dict[str, Any]) -> None:
        ctx = FireContext(self.scope, self.redis, self.keys, self, self, lambda: self.now)
        await (fire_nudge if job["type"] == "nudge.fire" else fire_checkin)(ctx, job)

    async def row(self, cid: UUID) -> Commitment | None:
        async with self.scope() as db:
            return await store.get(db, self.user, cid)

    async def press(self, action: str, cid: UUID, from_id: int | None = None) -> str:
        job = {"data": f"todo:{action}:{cid}", "from_id": from_id or self.tg_id, "chat_id": 1}
        return await answer_press(self.scope, self.service, job)

    async def activity(self) -> list[Activity]:
        async with self.scope() as db:
            rows = await db.scalars(
                select(Activity).where(Activity.user_id == self.user).order_by(Activity.at)
            )
            return list(rows)


@pytest.fixture
async def w() -> AsyncIterator[World]:
    assert DB_URL
    await run_migrations(DB_URL)
    engine = make_engine(DB_URL)
    user, other = uuid.uuid4(), uuid.uuid4()
    tg_id = user.int % 10**12 + 10**13  # far outside real Telegram ids
    async with engine.begin() as conn:
        for uid, tg in ((user, tg_id), (other, tg_id + 1)):
            await conn.execute(
                text("INSERT INTO users (id, display_name) VALUES (:u, 'nudge-it')"), {"u": uid}
            )
            await conn.execute(
                text("INSERT INTO identities (user_id, kind, subject) VALUES (:u, 'telegram', :s)"),
                {"u": uid, "s": str(tg)},
            )
    try:
        yield World(engine, user, other, tg_id)
    finally:
        async with engine.begin() as conn:
            await conn.execute(
                text("DELETE FROM users WHERE id = ANY(:ids)"), {"ids": [user, other]}
            )
        await engine.dispose()


async def test_a_due_todo_is_nudged_once(w: World) -> None:
    cid = await w.add()
    assert await w.tick(DUE - timedelta(minutes=1)) == []
    [job] = await w.tick(DUE)
    [(chat_id, message, buttons)] = w.sent
    assert chat_id == w.tg_id
    assert message.endswith(": Call Sam")
    assert buttons == nudge_buttons(cid)
    assert list(w.turns.values()) == [(message, "telegram")]
    await w.run(job)  # redelivered
    assert await w.tick(DUE + timedelta(minutes=1)) == []
    assert len(w.sent) == len(w.turns) == 1
    [entry] = await w.activity()
    assert (entry.title, entry.kind, entry.outcome, entry.ref_id) == (
        "Call Sam",
        "nudge",
        None,
        cid,
    )
    row = await w.row(cid)
    assert row is not None
    assert (row.status, row.nudge_count, row.next_nudge_at) == ("open", 1, None)


async def test_retries_never_message_twice(w: World) -> None:
    await w.add()
    w.fail_send, w.busy = 1, 1
    with pytest.raises(TelegramError):
        await w.tick(DUE)
    job = {"type": "nudge.fire", "user_id": str(w.user), "due": index.score(DUE)}
    async with w.scope() as db:
        [row] = await store.list_unfinished(db, w.user, limit=5)
    job["commitment_id"] = str(row.id)
    with pytest.raises(TurnBusy):
        await w.run(job)
    await w.run(job)
    assert len(w.sent) == len(w.turns) == len(await w.activity()) == 1


@pytest.mark.parametrize("change", ["done", "moved", "deleted"])
async def test_a_changed_todo_sends_nothing(w: World, change: str) -> None:
    cid = await w.add()
    jobs = await w.tick(DUE, only="none")
    if change == "done":
        await w.service.complete(w.user, cid, tz="UTC")
    elif change == "moved":
        later = {"due_at": DUE + timedelta(days=1), "due_kind": "datetime"}
        await w.service.update(w.user, cid, later)
    else:
        await w.service.remove(w.user, cid)
    await w.run(jobs[0])
    assert w.sent == []


async def test_renaming_after_the_nudge_does_not_nudge_again(w: World) -> None:
    cid = await w.add()
    await w.tick(DUE)
    await w.service.update(w.user, cid, {"title": "Call Samira"})
    await w.tick(DUE + timedelta(minutes=5))
    assert len(w.sent) == 1


async def test_quiet_hours_wait_for_the_end(w: World) -> None:
    late = NOW.replace(hour=23)
    cid = await w.add(due=late)
    await w.save(checkin_enabled=False)
    await w.tick(late)
    assert w.sent == []
    row = await w.row(cid)
    assert row is not None
    assert row.due_at == late
    await w.tick(NOW.replace(hour=8) + timedelta(days=1))
    assert len(w.sent) == 1


async def test_a_late_nudge_waits_for_the_checkin(w: World) -> None:
    await w.add()
    await w.tick(DUE + timedelta(hours=3))
    assert w.sent == []
    await w.tick(NOW.replace(hour=8, minute=30) + timedelta(days=1))
    [(_, message, _)] = w.sent
    assert "First: Call Sam (from yesterday 2:00 pm)" in message


async def test_the_daily_cap(w: World) -> None:
    await w.save(max_per_day=1)
    await w.add("one")
    await w.add("two", DUE + timedelta(minutes=5))
    await w.tick(DUE)
    await w.tick(DUE + timedelta(minutes=5))
    assert len(w.sent) == 1


async def test_web_nudges_only_join_the_thread(w: World) -> None:
    await w.save(channel="web")
    await w.add()
    await w.tick(DUE)
    assert w.sent == []
    [(_, channel)] = w.turns.values()
    assert channel == "web"


async def test_a_user_who_blocked_the_bot_still_sees_it_in_the_thread(w: World) -> None:
    w.blocked = True
    await w.add()
    await w.tick(DUE)
    assert w.sent == []
    [(message, channel)] = w.turns.values()
    assert message.endswith(": Call Sam")
    assert channel == "web"


async def test_checkin_lists_today_and_repeats_daily(w: World) -> None:
    tomorrow = NOW.replace(hour=0) + timedelta(days=1)
    rent = await w.add("Pay rent", tomorrow, kind="date")
    await w.add("Next week", tomorrow + timedelta(days=7), kind="date")
    at = tomorrow.replace(hour=8, minute=30)
    [job] = await w.tick(at)
    await w.run(job)
    [(_, message, buttons)] = w.sent
    assert "First: Pay rent" in message
    assert "Next week" not in message
    row = await w.row(rent)
    assert row is not None
    assert buttons == checkin_buttons([row], None, now=at, tz="UTC")
    assert [j["due"] for j in await w.tick(at + timedelta(days=1))] == [
        index.score(at + timedelta(days=1))
    ]


async def test_an_empty_checkin_is_silent_but_stays_scheduled(w: World) -> None:
    await w.save()
    at = NOW.replace(hour=8, minute=30) + timedelta(days=1)
    await w.tick(at)
    assert w.sent == []
    assert w.turns == {}
    assert len(await w.tick(at + timedelta(days=1))) == 1


async def test_changing_quiet_hours_decides_a_held_nudge_again(w: World) -> None:
    """10:00 typed for 10 pm held a nudge until the next morning; fixing it changed nothing."""
    cid = await w.add()
    snoozed = await w.add("Water plants")
    await w.service.snooze(w.user, snoozed, NOW + timedelta(hours=6))
    await w.save(quiet_start="10:00", quiet_end="08:00")
    await w.tick(DUE, only="nudge.fire")
    assert w.sent == []

    async def change(**new: Any) -> None:
        async with w.scope() as db:
            done = await changes.save_prefs(db, w.user, NudgePrefs(**new), tz="UTC", now=w.now)
        await changes.apply(w.redis, w.keys, w.user, done)

    w.now = DUE + timedelta(minutes=1)
    await change(quiet_start="11:00", quiet_end="20:00")  # still quiet, but for less long
    await w.tick(w.now, only="nudge.fire")
    assert w.sent == []
    row = await w.row(cid)
    assert row is not None
    assert row.next_nudge_at == NOW.replace(hour=20)

    await change(quiet_start="11:00", quiet_end="20:00", tone="direct")  # nothing about holding
    row = await w.row(cid)
    assert row is not None
    assert row.next_nudge_at == NOW.replace(hour=20)

    w.now += timedelta(minutes=1)
    await change(quiet_start="22:00", quiet_end="08:00")
    await w.tick(w.now, only="nudge.fire")
    assert [text for _, text, _ in w.sent if "Call Sam" in text] != []
    assert len(w.sent) == 1  # the snoozed one keeps its time


async def test_resuming_sends_what_was_missed_during_the_pause(w: World) -> None:
    """Issue 30, live: paused, asked for a reminder, resumed after it was due: nothing came."""
    midnight = NOW.replace(hour=0) + timedelta(days=1)
    await w.save(paused_until=midnight)
    await w.add()
    await w.tick(DUE, only="nudge.fire")
    assert w.sent == []
    w.now = DUE + timedelta(minutes=10)
    async with w.scope() as db:
        done = await changes.save_prefs(db, w.user, NudgePrefs(), tz="UTC", now=w.now)
    await changes.apply(w.redis, w.keys, w.user, done)
    await w.tick(w.now, only="nudge.fire")
    assert ["Call Sam" in text for _, text, _ in w.sent] == [True]


async def test_turning_the_checkin_off_keeps_what_was_left_to_it(w: World) -> None:
    """A pause leaves a due reminder to the next check-in. No check-in: it comes after the pause."""
    midnight = NOW.replace(hour=0) + timedelta(days=1)
    await w.save(paused_until=midnight)
    cid = await w.add()
    await w.tick(DUE, only="nudge.fire")
    row = await w.row(cid)
    assert row is not None
    assert row.next_nudge_at is None  # left to the check-in
    w.now = DUE + timedelta(hours=2)
    async with w.scope() as db:
        new = NudgePrefs(paused_until=midnight, checkin_enabled=False)
        done = await changes.save_prefs(db, w.user, new, tz="UTC", now=w.now)
    await changes.apply(w.redis, w.keys, w.user, done)
    await w.tick(w.now, only="nudge.fire")
    assert w.sent == []  # still paused
    await w.tick(midnight + timedelta(hours=9), only="nudge.fire")
    assert ["Call Sam" in text for _, text, _ in w.sent] == [True]


async def test_a_new_time_zone_decides_a_held_nudge_again(w: World) -> None:
    late = NOW.replace(hour=23)
    cid = await w.add(due=late)
    await w.tick(late, only="nudge.fire")
    assert w.sent == []
    async with w.scope() as db:  # 23:00 UTC is 4 in the afternoon in Los Angeles
        done = await changes.change_timezone(
            db, w.user, seen="UTC", new="America/Los_Angeles", now=w.now
        )
    assert done is not None
    await changes.apply(w.redis, w.keys, w.user, done)
    await w.tick(late + timedelta(minutes=1), only="nudge.fire")
    assert len(w.sent) == 1
    row = await w.row(cid)
    assert row is not None
    assert row.next_nudge_at is None


async def test_a_paused_checkin_and_a_stale_one_stay_silent(w: World) -> None:
    await w.save(paused_until=NOW + timedelta(days=2))
    await w.add("Pay rent", NOW.replace(hour=0), kind="date")
    at = NOW.replace(hour=8, minute=30) + timedelta(days=1)
    await w.tick(at)
    await w.tick(at + timedelta(days=1, hours=6))  # six hours late
    assert w.sent == []
    await w.tick(at + timedelta(days=2))
    assert len(w.sent) == 1


async def test_a_quiet_undated_todo_is_asked_about_once_a_week(w: World) -> None:
    w.now = NOW - timedelta(days=8)
    cid = await w.add("Learn piano", None)
    asked: list[int] = []
    for days in (1, 2, 7, 8):
        at = NOW.replace(hour=8, minute=30) + timedelta(days=days)
        w.now = at - timedelta(hours=1)
        await w.save()  # plans the next check-in: today's
        before = len(w.sent)
        await w.tick(at)
        if len(w.sent) > before:
            asked.append(days)
    assert asked == [1, 8]
    assert w.sent[0][1] == "Still on your mind? Learn piano"
    assert await w.press("k", cid) == "Keeping it: Learn piano"
    assert await w.press("x", cid) == "Dropped: Learn piano"
    assert await w.press("x", cid) == "That to-do is already gone."


async def test_buttons(w: World) -> None:
    cid = await w.add(recurrence=RepeatRule(freq="daily", time="14:00"))
    await w.tick(DUE)
    assert await w.press("d", cid, w.tg_id + 1) == "That to-do is already gone."  # not theirs
    assert await w.press("d", cid, 999) == "That to-do is already gone."  # nobody
    assert await w.press("s", cid) == "Snoozed until today 3:00 pm: Call Sam"
    await w.tick(DUE + timedelta(hours=1))
    assert len(w.sent) == 2
    assert await w.press("t", cid) == "Moved to tomorrow 2:00 pm: Call Sam"
    w.now = DUE + timedelta(days=1)
    assert await w.press("d", cid) == "Done: Call Sam ✅ Next: tomorrow 2:00 pm"
    assert await w.press("d", cid) == "Already done ✅"
    assert (await w.activity())[-1].outcome == "done"
    await w.tick(DUE + timedelta(days=2))
    assert len(w.sent) == 3


async def test_quick_time_buttons(w: World) -> None:
    cid = await w.add()
    assert await w.press("h", cid) == "Moved to today 3:00 pm: Call Sam"
    assert await w.press("n", cid) == "Moved to today 8:00 pm: Call Sam"
    assert await w.press("m", cid) == "Moved to tomorrow 9:00 am: Call Sam"
    assert await w.press("z", cid) == "No time set: Call Sam"
    assert await w.redis.zrange(w.keys.nudge_due(), 0, -1) == [f"k:{w.user}"]
    assert await w.press("u", cid) == "Undone: Call Sam"
    assert await w.row(cid) is None


async def test_a_repeat_keeps_repeating_after_a_quick_time(w: World) -> None:
    due = NOW.replace(hour=0)
    cid = await w.add(due=due, kind="date", recurrence=RepeatRule(freq="daily"))
    await w.press("n", cid)
    row = await w.row(cid)
    assert row is not None
    assert row.recurrence == {"freq": "daily", "time": "20:00"}


class Phone:
    """The Telegram side of the commands."""

    def __init__(self, w: World) -> None:
        self.w, self.shown = w, list[tuple[str, Any]]()
        self.ctx = CommandContext(
            tg=self,  # type: ignore[arg-type]
            redis=w.redis,
            keys=w.keys,
            settings=Settings(environment="test", database_url=None),
            session_scope=w.scope,
        )

    async def send_message(self, _chat: int, text: str, *, buttons: Any = None) -> None:
        self.shown.append((text, buttons))

    async def edit_message_text(
        self, _chat: int, _msg: int, text: str, *, buttons: Any = None
    ) -> None:
        self.shown.append((text, buttons))

    async def answer_callback_query(self, _id: str) -> None: ...

    async def say(self, text: str) -> tuple[str, Any]:
        job: Any = {"text": text, "chat_id": 1, "from_id": self.w.tg_id}
        assert await handle_command(self.ctx, job)
        return self.shown[-1]

    async def tap(self, data: str, from_id: int | None = None) -> tuple[str, Any]:
        job: Any = {"data": data, "chat_id": 1, "message_id": 5, "message_text": "old"}
        await handle_callback(self.ctx, {**job, "from_id": from_id or self.w.tg_id})
        return self.shown[-1]


async def test_the_todos_command_lists_only_my_own(w: World) -> None:
    phone = Phone(w)
    assert (await phone.say("/todos"))[1] is None
    cid = await w.add("Buy milk", None)
    async with w.scope() as db:
        await store.create(db, w.other, NewCommitment("Secret", "web", "manual"), now=NOW)
    text_, buttons = await phone.say("/todos@some_bot")
    assert text_ == "Any time\n• Buy milk"
    assert buttons == [[("✅ Buy milk", f"todo:d:{cid}")]]


async def test_the_nudges_command_pauses_resumes_and_changes_tone(w: World) -> None:
    phone = Phone(w)
    text_, buttons = await phone.say("/nudges")
    assert text_.startswith("Nudges: on\nTone: gentle\nQuiet hours: 10:00 pm to 8:00 am")
    assert [b for row in buttons for _, b in row] == ["nudge:pause", "nudge:tone:direct"]
    paused, buttons = await phone.tap("nudge:pause")
    assert paused.startswith("Nudges: paused until tomorrow 12:00 am")
    assert buttons[0] == [("Resume", "nudge:resume")]
    await phone.tap("nudge:tone:direct")
    assert (await phone.tap("nudge:resume"))[0].startswith("Nudges: on\nTone: direct")
    before = len(phone.shown)
    await phone.tap("nudge:pause", from_id=w.tg_id + 5)  # nobody we know
    await phone.tap("nudge:tone:rude")
    assert len(phone.shown) == before
    async with w.scope() as db:
        assert (await prefs.load(db, w.user)).tone == "direct"
        assert (await prefs.load(db, w.other)).tone == "gentle"


async def test_the_timezone_command_moves_dates_and_checkins(w: World) -> None:
    phone = Phone(w)
    cid = await w.add(due=NOW.replace(hour=0), kind="date")
    assert (await phone.say("/timezone"))[0].startswith("I don't know your time zone yet")
    assert "don't know that place" in (await phone.say("/timezone Atlantis"))[0]
    answer = (await phone.say("/timezone  new   delhi"))[0]
    assert answer.startswith("Time zone set to Asia/Kolkata")
    assert "already have a time" in answer  # those are moments and stay put
    row = await w.row(cid)
    assert row is not None
    assert row.due_at == datetime(2026, 12, 27, 18, 30, tzinfo=UTC)
    async with w.scope() as db:
        at = await prefs.next_checkin_at(db, w.user)
    assert at is not None
    assert (at.hour, at.minute) == (3, 0)
    assert await w.redis.zscore(w.keys.nudge_due(), f"k:{w.user}") == at.timestamp()
    assert (await phone.say("/timezone"))[0].startswith("Your time zone is Asia/Kolkata")
