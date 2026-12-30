"""Telegram memory surface (spec 4.13): /where, /profile, /forget, buttons, callbacks."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import fakeredis
import pytest

from budbyte_api import repo
from budbyte_api.chat.service import TurnBusy
from budbyte_api.chat.telegram_reply import reply_to_message
from budbyte_api.graphs import TurnDelta, TurnDone
from budbyte_api.graphs.state import EpisodeCard, ForgetAction, TurnAction
from budbyte_api.models import User
from budbyte_api.redis_keys import RedisKeys
from budbyte_api.settings import Settings
from budbyte_api.telegram.cards import NO_EPISODE, where_card
from budbyte_api.telegram.client import TelegramError
from budbyte_api.telegram.commands import CommandContext
from budbyte_api.telegram.memory_buttons import forget_buttons, proposal_buttons
from budbyte_api.worker import handle_job
from tests.memory_api_env import FakeMemory

NOW = datetime(2026, 12, 13, 12, 0, tzinfo=UTC)
TG_ID = 42
OTHER_TG_ID = 99


# --- where_card (pure) -------------------------------------------------------------------


def _card(**kw: Any) -> EpisodeCard:
    base: EpisodeCard = {
        "id": "e1",
        "title": "Trip plan",
        "summary": "Planning Lisbon.",
        "open_threads": ["book flights", "ask Sam about hotels"],
        "ended_at": (NOW - timedelta(hours=2)).isoformat(),
    }
    return {**base, **kw}  # type: ignore[typeddict-item]


def test_card_matches_the_spec_layout() -> None:
    assert where_card(_card(), NOW, "UTC") == (
        "📍 Where you left off (2 hours ago)\n"
        "Trip plan\n"
        "\n"
        "Planning Lisbon.\n"
        "\n"
        "Loose ends:\n"
        "• book flights\n"
        "• ask Sam about hotels"
    )


def test_missing_summary_omits_that_block() -> None:
    text = where_card(_card(summary=None), NOW, "UTC")
    assert text == (
        "📍 Where you left off (2 hours ago)\n"
        "Trip plan\n"
        "\n"
        "Loose ends:\n"
        "• book flights\n"
        "• ask Sam about hotels"
    )


def test_no_threads_omits_loose_ends() -> None:
    text = where_card(_card(open_threads=[]), NOW, "UTC")
    assert "Loose ends" not in text
    assert text.endswith("Planning Lisbon.")


def test_no_episode_copy() -> None:
    assert where_card(None, NOW, "UTC") == NO_EPISODE
    assert NO_EPISODE == (
        "Nothing to pick up yet. Once we've talked for a bit, I'll keep track of "
        "where you left off."
    )


@pytest.mark.parametrize(
    ("delta", "expected"),
    [
        (timedelta(seconds=20), "just now"),
        (timedelta(minutes=1), "1 minute ago"),
        (timedelta(minutes=45), "45 minutes ago"),
        (timedelta(hours=1), "1 hour ago"),
        (timedelta(hours=5), "5 hours ago"),
        (timedelta(days=1), "1 day ago"),
        (timedelta(days=3), "3 days ago"),
        (timedelta(days=30), "13 Nov"),
        (timedelta(seconds=-30), "just now"),
    ],
)
def test_relative_time(delta: timedelta, expected: str) -> None:
    card = _card(ended_at=(NOW - delta).isoformat())
    assert where_card(card, NOW, "UTC").splitlines()[0] == f"📍 Where you left off ({expected})"


def test_old_dates_use_the_users_timezone() -> None:
    ended = datetime(2026, 11, 1, 22, 30, tzinfo=UTC)  # already 2 Nov in Dubai
    first = where_card(_card(ended_at=ended.isoformat()), NOW, "Asia/Dubai").splitlines()[0]
    assert first == "📍 Where you left off (2 Nov)"


# --- harness -----------------------------------------------------------------------------


@dataclass
class Tg:
    sent: list[tuple[int, str, list[list[tuple[str, str]]] | None]] = field(
        default_factory=lambda: []
    )
    edited: list[tuple[int, int, str]] = field(default_factory=lambda: [])
    edited_buttons: list[list[list[tuple[str, str]]] | None] = field(default_factory=lambda: [])
    answered: list[str] = field(default_factory=lambda: [])
    edit_fails: bool = False

    async def send_message(
        self, chat_id: int, text: str, *, buttons: list[list[tuple[str, str]]] | None = None
    ) -> None:
        self.sent.append((chat_id, text, buttons))

    async def edit_message_text(
        self,
        chat_id: int,
        message_id: int,
        text: str,
        *,
        buttons: list[list[tuple[str, str]]] | None = None,
    ) -> None:
        if self.edit_fails:
            raise TelegramError("too old")
        self.edited.append((chat_id, message_id, text))
        self.edited_buttons.append(buttons)

    async def answer_callback_query(self, callback_id: str) -> None:
        self.answered.append(callback_id)

    async def send_chat_action(self, chat_id: int, action: str = "typing") -> None:
        return None


class _Scope:
    async def __aenter__(self) -> object:
        return object()

    async def __aexit__(self, *_a: object) -> None:
        return None


class Chat:
    def __init__(self, memory: FakeMemory) -> None:
        self.memory = memory
        self.actions: tuple[TurnAction, ...] = ()
        self.reply = "done"
        self.hidden: list[str] = []
        self.busy = False

    async def hide_history(self, user_id: str) -> None:
        if self.busy:
            raise TurnBusy
        self.hidden.append(user_id)

    async def turn(self, user_id: str, channel: str, text: str, **_kw: Any):  # type: ignore[no-untyped-def]
        yield TurnDelta(self.reply[:2])
        yield TurnDone("m1", "full", self.reply, actions=self.actions)


@dataclass
class Env:
    tg: Tg
    memory: FakeMemory
    chat: Chat
    ctx: CommandContext
    redis: fakeredis.FakeAsyncRedis
    keys: RedisKeys
    me: User
    stranger: User
    created: list[dict[str, Any]]

    async def command(self, text: str, *, from_id: int = TG_ID) -> None:
        job = {"type": "tg.message", "chat_id": from_id, "from_id": from_id, "text": text}
        await handle_job(job, ctx=self.ctx, chat=self.chat)  # type: ignore[arg-type]
        assert self.created == []  # commands never create a user

    async def press(
        self,
        data: str,
        *,
        from_id: int = TG_ID,
        message_id: int = 7,
        text: str | None = None,
        buttons: list[list[tuple[str, str]]] | None = None,
    ) -> None:
        job: dict[str, Any] = {
            "type": "tg.callback",
            "chat_id": from_id,
            "from_id": from_id,
            "message_id": message_id,
            "callback_id": "cb1",
            "data": data,
        }
        if text is not None:
            job["message_text"] = text
            job["message_buttons"] = [[list(b) for b in row] for row in buttons or []]
        await handle_job(job, ctx=self.ctx, chat=self.chat)  # type: ignore[arg-type]
        assert self.created == []  # a button press never creates a user


@pytest.fixture
def env(
    settings: Settings,
    fake_redis: fakeredis.FakeAsyncRedis,
    keys: RedisKeys,
    monkeypatch: pytest.MonkeyPatch,
) -> Env:
    me = User(id=uuid4(), display_name="Ann", timezone="UTC", is_admin=False)
    stranger = User(id=uuid4(), display_name="Bob", timezone="UTC", is_admin=False)
    known = {TG_ID: me, OTHER_TG_ID: stranger}
    created: list[dict[str, Any]] = []

    async def user_by_telegram(_db: object, tg_id: int) -> User | None:
        return known.get(tg_id)

    async def create(_db: object, **kw: Any) -> User:
        created.append(kw)  # only a chat message may do this
        return me

    monkeypatch.setattr(repo, "user_by_telegram", user_by_telegram, raising=False)
    monkeypatch.setattr(repo, "get_or_create_telegram_user", create)
    memory = FakeMemory()
    chat = Chat(memory)
    tg = Tg()
    ctx = CommandContext(
        tg=tg,  # type: ignore[arg-type]
        redis=fake_redis,
        keys=keys,
        settings=settings,
        session_scope=lambda: _Scope(),  # type: ignore[arg-type, return-value]
        memory=memory,  # type: ignore[arg-type]
        chat=chat,  # type: ignore[arg-type]
    )
    return Env(tg, memory, chat, ctx, fake_redis, keys, me, stranger, created)


# --- commands ----------------------------------------------------------------------------


async def test_where_shows_the_card_as_plain_text(env: Env) -> None:
    env.memory.episodes.cards[env.me.id] = _card(
        ended_at=(datetime.now(UTC) - timedelta(hours=2)).isoformat()
    )
    await env.command("/where")
    [(chat_id, text, buttons)] = env.tg.sent
    assert chat_id == TG_ID
    assert text.startswith("📍 Where you left off (2 hours ago)\nTrip plan")
    assert buttons is None
    assert env.memory.episodes.calls == [env.me.id]


async def test_where_with_nothing_or_unknown_user_gets_the_empty_copy(env: Env) -> None:
    await env.command("/where")
    await env.command("/where@BudByteBot", from_id=1234)
    assert [t for _, t, _ in env.tg.sent] == [NO_EPISODE, NO_EPISODE]


async def test_profile_empty(env: Env) -> None:
    await env.command("/profile")
    [(_, text, buttons)] = env.tg.sent
    assert text == "Your profile is empty. Tell me about yourself and I'll suggest one."
    assert buttons is None


async def test_profile_shows_markdown_and_proposal_buttons(env: Env) -> None:
    await env.memory.profiles.save(env.me.id, "# About Ann", 0)
    rid = env.memory.profiles.propose(env.me.id, "# About Ann\nLikes tea")
    await env.command("/profile")
    assert env.tg.sent[0][1] == "# About Ann"
    assert env.tg.sent[0][2] is None
    _, text, buttons = env.tg.sent[-1]
    assert "Likes tea" in text
    assert buttons == [[("Apply", f"prof:a:{rid}"), ("Dismiss", f"prof:d:{rid}")]]


async def test_long_profile_is_split_under_the_limit(env: Env) -> None:
    await env.memory.profiles.save(env.me.id, "\n".join(["line " * 10] * 150), 0)
    rid = env.memory.profiles.propose(env.me.id, "p " * 2500)
    await env.command("/profile")
    assert len(env.tg.sent) >= 3
    assert all(len(t) <= 4096 for _, t, _ in env.tg.sent)
    with_buttons = [i for i, (_, _, b) in enumerate(env.tg.sent) if b]
    assert with_buttons == [len(env.tg.sent) - 1]  # only the last part
    assert env.tg.sent[-1][2] == [[("Apply", f"prof:a:{rid}"), ("Dismiss", f"prof:d:{rid}")]]


async def test_forget_command_explains(env: Env) -> None:
    await env.command("/forget")
    assert env.tg.sent == [(TG_ID, "Tell me what to forget, e.g. 'forget my old address'.", None)]


async def test_commands_without_memory_say_the_database_is_down(env: Env) -> None:
    ctx = CommandContext(
        tg=env.tg,  # type: ignore[arg-type]
        redis=env.redis,
        keys=env.keys,
        settings=env.ctx.settings,
        session_scope=env.ctx.session_scope,
    )
    job = {"type": "tg.message", "chat_id": TG_ID, "from_id": TG_ID, "text": "/where"}
    await handle_job(job, ctx=ctx, chat=env.chat)  # type: ignore[arg-type]
    assert "can't reach my database" in env.tg.sent[0][1]


# --- reply buttons -----------------------------------------------------------------------


def _action(memory_id: UUID, label: str = "my old address") -> TurnAction:
    return ForgetAction(type="forget", memory_id=str(memory_id), label=label)


async def test_reply_attaches_forget_buttons_to_the_last_part_only(env: Env) -> None:
    a, b = uuid4(), uuid4()
    env.chat.actions = (_action(a, "old address"), _action(b, "old phone"))
    env.chat.reply = ("para one " * 300 + "\n\n") * 3 + "end"
    job = {"type": "tg.message", "chat_id": TG_ID, "from_id": TG_ID, "text": "hi", "update_id": 5}
    await reply_to_message(env.ctx, env.chat, job)  # type: ignore[arg-type]
    assert len(env.tg.sent) >= 2
    assert all(b_ is None for _, _, b_ in env.tg.sent[:-1])
    assert env.tg.sent[-1][2] == [
        [("Forget: old address", f"mem:f:{a}")],
        [("Forget: old phone", f"mem:f:{b}")],
        [("Keep everything", "mem:k")],
    ]


async def test_reply_without_actions_has_no_buttons(env: Env) -> None:
    job = {"type": "tg.message", "chat_id": TG_ID, "from_id": TG_ID, "text": "hi", "update_id": 6}
    await reply_to_message(env.ctx, env.chat, job)  # type: ignore[arg-type]
    assert env.tg.sent[-1][2] is None


async def test_buttons_survive_a_failed_send_and_retry(
    env: Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    mid = uuid4()
    env.chat.actions = (_action(mid),)
    real = env.tg.send_message
    calls = {"n": 0}

    async def flaky(chat_id: int, text: str, *, buttons: Any = None) -> None:
        calls["n"] += 1
        if calls["n"] == 1:
            raise TelegramError("down")
        await real(chat_id, text, buttons=buttons)

    monkeypatch.setattr(env.tg, "send_message", flaky)
    job = {"type": "tg.message", "chat_id": TG_ID, "from_id": TG_ID, "text": "hi", "update_id": 8}
    with pytest.raises(TelegramError):
        await reply_to_message(env.ctx, env.chat, job)  # type: ignore[arg-type]
    await reply_to_message(env.ctx, env.chat, job)  # type: ignore[arg-type]
    assert env.tg.sent[-1][2] is not None
    assert env.tg.sent[-1][2][0] == [("Forget: my old address", f"mem:f:{mid}")]


def test_callback_data_fits_in_64_bytes() -> None:
    label = "x" * 60
    actions = [(label, str(uuid4())) for _ in range(3)]
    rows = [*forget_buttons(actions), *proposal_buttons(uuid4())]
    datas = [data for row in rows for _, data in row]
    assert len(datas) == 3 + 1 + 2
    assert all(len(d.encode()) <= 64 for d in datas), datas


# --- callbacks ---------------------------------------------------------------------------


async def test_forget_button_deletes_and_edits(env: Env) -> None:
    m = env.memory.seed(env.me.id, "old address")
    await env.press(f"mem:f:{m.id}")
    assert env.tg.answered == ["cb1"]
    assert env.tg.edited == [(TG_ID, 7, "Forgotten ✅")]
    assert env.memory.rows[env.me.id] == {}
    assert env.chat.hidden == [str(env.me.id)]  # and the old chat can't be read back to it
    assert env.memory.episodes.dropped == [env.me.id]


async def test_forget_while_a_reply_is_written_keeps_the_button(env: Env) -> None:
    m = env.memory.seed(env.me.id, "old address")
    env.chat.busy = True
    await env.press(f"mem:f:{m.id}")
    assert env.tg.edited == []
    assert "Tap again" in env.tg.sent[-1][1]
    assert m.id in env.memory.rows[env.me.id]


async def test_forget_twice_says_already_gone(env: Env) -> None:
    m = env.memory.seed(env.me.id, "x")
    await env.press(f"mem:f:{m.id}")
    await env.press(f"mem:f:{m.id}")
    assert env.tg.edited[-1][2] == "That was already gone."


async def test_forwarded_button_cannot_touch_another_users_memory(env: Env) -> None:
    theirs = env.memory.seed(env.stranger.id, "secret")
    await env.press(f"mem:f:{theirs.id}")  # pressed by Ann
    assert env.tg.edited == [(TG_ID, 7, "That was already gone.")]
    assert theirs.id in env.memory.rows[env.stranger.id]


async def test_unknown_telegram_user_deletes_nothing(env: Env) -> None:
    m = env.memory.seed(env.me.id, "x")
    await env.press(f"mem:f:{m.id}", from_id=555)
    assert env.tg.edited == [(555, 7, "That was already gone.")]
    assert m.id in env.memory.rows[env.me.id]


async def test_garbage_ids_are_handled(env: Env) -> None:
    await env.press("mem:f:not-a-uuid")
    await env.press("mem:f:")
    await env.press("mem:zzz")
    await env.press("prof:a:not-a-uuid")
    await env.press("prof:x:" + str(uuid4()))
    assert env.tg.answered == ["cb1"] * 5
    assert all(t == "That was already gone." for _, _, t in env.tg.edited[:2])


async def test_keep_button(env: Env) -> None:
    await env.press("mem:k")
    assert env.tg.edited == [(TG_ID, 7, "Okay, I'll keep it.")]


async def test_apply_button(env: Env) -> None:
    rid = env.memory.profiles.propose(env.me.id, "# New")
    await env.press(f"prof:a:{rid}")
    assert env.memory.profiles.applied == [(env.me.id, rid)]
    assert env.tg.edited == [(TG_ID, 7, "Profile updated ✅")]


async def test_apply_stale_button(env: Env) -> None:
    rid = env.memory.profiles.propose(env.me.id)
    env.memory.profiles.stale.add(rid)
    await env.press(f"prof:a:{rid}")
    assert env.tg.edited == [
        (
            TG_ID,
            7,
            "Your profile changed since I suggested this, so I dropped the suggestion.",
        )
    ]


async def test_dismiss_button(env: Env) -> None:
    rid = env.memory.profiles.propose(env.me.id)
    await env.press(f"prof:d:{rid}")
    assert env.memory.profiles.dismissed == [(env.me.id, rid)]
    assert env.tg.edited == [(TG_ID, 7, "Okay, I won't change your profile.")]


async def test_profile_buttons_cannot_touch_another_users_proposal(env: Env) -> None:
    theirs = env.memory.profiles.propose(env.stranger.id)
    await env.press(f"prof:a:{theirs}")
    await env.press(f"prof:d:{theirs}")
    assert [t for _, _, t in env.tg.edited] == ["That was already gone."] * 2
    assert env.memory.profiles.applied == []
    assert env.memory.profiles.dismissed == []
    assert theirs in env.memory.profiles.proposals[env.stranger.id]


async def test_old_message_falls_back_to_a_new_one(env: Env) -> None:
    env.tg.edit_fails = True
    await env.press("mem:k")
    assert env.tg.sent == [(TG_ID, "Okay, I'll keep it.", None)]


async def test_login_callbacks_still_route_to_login(env: Env) -> None:
    await env.press("login:abc:1")  # unknown code: the existing flow closes with EXPIRED
    assert env.tg.edited
    assert "expired" in env.tg.edited[0][2]


# --- forget UX: keep the buddy's reply, change only the buttons ---------------------------

REPLY = "Got it, I'll remember both."


def _reply_rows(a: UUID, b: UUID) -> list[list[tuple[str, str]]]:
    return forget_buttons([("old address", str(a)), ("old phone", str(b))])


async def test_forget_appends_a_line_and_drops_only_the_pressed_button(env: Env) -> None:
    a = env.memory.seed(env.me.id, "old address")
    b = env.memory.seed(env.me.id, "old phone")
    rows = _reply_rows(a.id, b.id)
    await env.press(f"mem:f:{a.id}", text=REPLY, buttons=rows)
    assert env.tg.edited == [(TG_ID, 7, f"{REPLY}\n\nForgotten: old address ✅")]
    assert env.tg.edited_buttons == [[rows[1], rows[2]]]
    assert a.id not in env.memory.rows[env.me.id]
    assert b.id in env.memory.rows[env.me.id]


async def test_forgetting_the_last_item_drops_keep_everything_too(env: Env) -> None:
    a = env.memory.seed(env.me.id, "old address")
    rows = forget_buttons([("old address", str(a.id))])
    await env.press(f"mem:f:{a.id}", text=REPLY, buttons=rows)
    assert env.tg.edited_buttons == [None]


async def test_forget_already_gone_keeps_the_reply_text(env: Env) -> None:
    theirs = env.memory.seed(env.stranger.id, "secret")
    rows = forget_buttons([("secret", str(theirs.id))])
    await env.press(f"mem:f:{theirs.id}", text=REPLY, buttons=rows)
    assert env.tg.edited == [(TG_ID, 7, f"{REPLY}\n\nThat was already gone.")]
    assert theirs.id in env.memory.rows[env.stranger.id]


async def test_keep_removes_every_button_and_appends(env: Env) -> None:
    a, b = uuid4(), uuid4()
    await env.press("mem:k", text=REPLY, buttons=_reply_rows(a, b))
    assert env.tg.edited == [(TG_ID, 7, f"{REPLY}\n\nOkay, I'll keep it.")]
    assert env.tg.edited_buttons == [None]


async def test_status_line_goes_in_a_new_message_when_the_reply_is_near_the_limit(
    env: Env,
) -> None:
    a = env.memory.seed(env.me.id, "old address")
    b = env.memory.seed(env.me.id, "old phone")
    rows = _reply_rows(a.id, b.id)
    long_reply = "w" * 4090
    await env.press(f"mem:f:{a.id}", text=long_reply, buttons=rows)
    assert env.tg.edited == [(TG_ID, 7, long_reply)]  # text untouched, buttons updated
    assert env.tg.edited_buttons == [[rows[1], rows[2]]]
    assert env.tg.sent == [(TG_ID, "Forgotten: old address ✅", None)]


async def test_apply_version_conflict_button(env: Env, monkeypatch: pytest.MonkeyPatch) -> None:
    from budbyte_api.memory.profile import VersionConflict

    rid = env.memory.profiles.propose(env.me.id)

    async def conflict(_user: UUID, _rev: UUID) -> None:
        raise VersionConflict

    monkeypatch.setattr(env.memory.profiles, "apply", conflict)
    await env.press(f"prof:a:{rid}")
    assert env.tg.edited == [
        (TG_ID, 7, "Your profile changed at the same time. Try again from /profile.")
    ]


# --- quick taps: the second press still carries the message as it was before the first ---------


async def test_two_quick_taps_never_bring_a_used_button_back(env: Env) -> None:
    a = env.memory.seed(env.me.id, "old address")
    b = env.memory.seed(env.me.id, "old phone")
    rows = _reply_rows(a.id, b.id)
    for item in (a, b):
        await env.press(f"mem:f:{item.id}", text=REPLY, buttons=rows)
    assert env.tg.edited_buttons == [[rows[1], rows[2]], None]
    assert env.tg.edited[-1][2] == (
        f"{REPLY}\n\nForgotten: old address ✅\n\nForgotten: old phone ✅"
    )


async def test_the_same_button_tapped_twice_counts_once(env: Env) -> None:
    a = env.memory.seed(env.me.id, "old address")
    b = env.memory.seed(env.me.id, "old phone")
    for _ in range(2):
        await env.press(f"mem:f:{a.id}", text=REPLY, buttons=_reply_rows(a.id, b.id))
    assert env.tg.edited == [(TG_ID, 7, f"{REPLY}\n\nForgotten: old address ✅")]
    assert env.tg.sent == []


async def test_a_busy_tap_can_be_repeated(env: Env) -> None:
    a = env.memory.seed(env.me.id, "old address")
    rows = _reply_rows(a.id, uuid4())
    env.chat.busy = True
    await env.press(f"mem:f:{a.id}", text=REPLY, buttons=rows)
    env.chat.busy = False
    await env.press(f"mem:f:{a.id}", text=REPLY, buttons=rows)
    assert env.tg.edited == [(TG_ID, 7, f"{REPLY}\n\nForgotten: old address ✅")]
