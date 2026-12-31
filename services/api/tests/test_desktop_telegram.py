"""PCs from Telegram: /pair, /pc, and the buttons under a question."""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import timedelta
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import fakeredis
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from pydantic import SecretStr

from budbyte_api.chat import telegram_reply
from budbyte_api.desktop import pairing, presence, replies, service
from budbyte_api.graphs import TurnDone, TurnEvent
from budbyte_api.redis_keys import RedisKeys
from budbyte_api.settings import Settings
from budbyte_api.telegram import desktop_buttons
from budbyte_api.telegram.client import TelegramRefusedError
from budbyte_api.telegram.commands import CommandContext
from budbyte_api.worker import handle_job
from budbyte_protocol.actions import Lock, OpenApp, Volume
from budbyte_protocol.signing import private_key_to_text, public_key_to_text
from tests.desktop_fakes import NOW, FakeStore

ME, STRANGER = 42, 77
Buttons = list[list[tuple[str, str]]]


class Tg:
    def __init__(self) -> None:
        self.sent: list[tuple[str, Buttons | None]] = []
        self.edits: list[tuple[int, str, Buttons | None]] = []
        self.too_old = False

    async def send_message(self, _chat: int, text: str, *, buttons: Any = None) -> Any:
        self.sent.append((text, buttons))
        return {"message_id": 100 + len(self.sent)}

    async def edit_message_text(
        self, _chat: int, message_id: int, text: str, *, buttons: Any = None
    ) -> None:
        if self.too_old:
            raise TelegramRefusedError("old")
        self.edits.append((message_id, text, buttons))

    async def answer_callback_query(self, _id: str) -> None: ...

    async def send_chat_action(self, _chat: int, _action: str = "typing") -> None: ...


class World:
    def __init__(self, fake: FakeStore, ctx: CommandContext, tg: Tg) -> None:
        self.store, self.ctx, self.tg = fake, ctx, tg
        self.me: Any = SimpleNamespace(
            id=uuid4(), is_admin=True, display_name="Sam", timezone="UTC"
        )
        self.other = SimpleNamespace(id=uuid4(), is_admin=True, display_name="X", timezone="UTC")
        self.chat: Any = None

    async def pc(self, name: str = "Desk PC", *, on: bool = True, **kw: Any) -> Any:
        row = self.store.pc(self.me.id, name, **kw)
        if on:
            await presence.set_online(self.ctx.redis, self.ctx.keys, row.id)
        return row

    async def say(self, text: str, **kw: Any) -> tuple[str, Buttons | None]:
        job = {"type": "tg.message", "chat_id": ME, "from_id": ME, "text": text, **kw}
        await handle_job(job, ctx=self.ctx, chat=self.chat)
        return self.tg.sent[-1]

    async def tap(self, data: str, *, by: int = ME, text: str = "question") -> None:
        job = {
            "type": "tg.callback",
            "chat_id": by,
            "from_id": by,
            "message_id": 9,
            "callback_id": "c",
            "data": data,
            "message_text": text,
        }
        await handle_job(job, ctx=self.ctx, chat=self.chat)

    async def ask(self, action: Any = None, **kw: Any) -> Any:
        """A question that waits for its answer."""
        pc = next(iter(self.store.pcs.values()), None) or await self.pc()
        desk = desktop_buttons.desktop_service(self.ctx)
        assert desk is not None
        got: Any = await desk.request(
            self.me, pc, action or Lock(), channel="telegram", reason="r", chat_id=ME, **kw
        )
        return got.action

    async def code(self) -> tuple[str, str]:
        key = public_key_to_text(Ed25519PrivateKey.generate().public_key())
        return await pairing.start(self.ctx.redis, self.ctx.keys, name="Desk PC", public_key=key)


@pytest.fixture
def w(
    settings: Settings,
    fake_redis: fakeredis.FakeAsyncRedis,
    keys: RedisKeys,
    monkeypatch: pytest.MonkeyPatch,
) -> World:
    fake, tg = FakeStore(), Tg()
    signing = SecretStr(private_key_to_text(Ed25519PrivateKey.generate()))
    ctx = CommandContext(
        tg=tg,  # type: ignore[arg-type]
        redis=fake_redis,
        keys=keys,
        settings=settings.model_copy(update={"device_signing_key": signing}),
        session_scope=fake.scope,
    )
    world = World(fake, ctx, tg)

    async def by_telegram(_db: Any, tg_id: int) -> Any:
        return {ME: world.me, STRANGER: world.other}.get(tg_id)

    async def get_or_create(_db: Any, *, tg_id: int, **_: Any) -> Any:
        return await by_telegram(_db, tg_id)

    monkeypatch.setattr(service, "store", fake)
    monkeypatch.setattr(desktop_buttons, "store", fake)
    monkeypatch.setattr(telegram_reply, "store", fake)
    monkeypatch.setattr(service.activity, "add", fake.add_activity)
    monkeypatch.setattr(desktop_buttons, "utc_now", lambda: NOW)
    monkeypatch.setattr(desktop_buttons.repo, "user_by_telegram", by_telegram)
    monkeypatch.setattr(desktop_buttons.repo, "get_or_create_telegram_user", get_or_create)
    return world


# --- pairing ---


async def test_pair_without_a_code_explains_how(w: World) -> None:
    text, buttons = await w.say("/pair")
    assert "/pair" in text
    assert "PC" in text
    assert buttons is None


async def test_pairing_with_the_right_number(w: World) -> None:
    code, number = await w.code()
    text, buttons = await w.say(f"/pair {code.lower()}")
    assert "Desk PC" in text
    assert buttons is not None
    assert [label for label, _ in buttons[0]].count(number) == 1
    await w.tap(next(data for label, data in buttons[0] if label == number))
    [pc] = w.store.pcs.values()
    assert (pc.name, pc.user_id) == ("Desk PC", w.me.id)
    assert "Desk PC" in w.tg.edits[-1][1]


async def test_a_second_tap_does_not_take_the_good_news_back(w: World) -> None:
    code, number = await w.code()
    _, buttons = await w.say(f"/pair {code}")
    assert buttons is not None
    everything = [b for row in buttons for b in row]
    await w.tap(next(d for label, d in everything if label == number))
    for _, data in everything:  # the right one again, a wrong one, Cancel
        await w.tap(data)
    assert w.tg.edits[-1][1] == replies.paired("Desk PC")
    assert len(w.store.pcs) == 1


@pytest.mark.parametrize("wrong", ["a number", "Cancel"])
async def test_a_wrong_number_or_cancel_ends_it(w: World, wrong: str) -> None:
    code, number = await w.code()
    _, buttons = await w.say(f"/pair {code}")
    assert buttons is not None
    everything = [b for row in buttons for b in row]
    right = next(d for label, d in everything if label == number)
    others = {"Cancel": "Cancel", "a number": next(x for x, _ in buttons[0] if x != number)}
    bad = next(d for label, d in everything if label == others[wrong])
    await w.tap(bad)
    await w.tap(right)  # too late
    assert w.store.pcs == {}


async def test_somebody_elses_tap_pairs_nothing(w: World) -> None:
    code, number = await w.code()
    _, buttons = await w.say(f"/pair {code}")
    assert buttons is not None
    await w.tap(next(d for label, d in buttons[0] if label == number), by=STRANGER)
    assert w.store.pcs == {}


async def test_a_code_in_a_forwarded_message_is_not_used(w: World) -> None:
    code, _ = await w.code()
    text, buttons = await w.say(f"/pair {code}", forwarded=True)
    assert buttons is None
    assert text == replies.pair_forwarded()


async def test_codes_cant_be_guessed_for_ever(w: World) -> None:
    for _ in range(pairing.CLAIM_LIMIT):
        assert (await w.say("/pair AAAA-AAAA"))[0] == replies.bad_code()
    code, _ = await w.code()
    text, buttons = await w.say(f"/pair {code}")
    assert (text, buttons) == (replies.too_many_codes(), None)


@pytest.mark.parametrize("command", ["/pair ABCD-EFGH", "/pc"])
async def test_who_may_not_use_it_and_where_it_is_off(w: World, command: str) -> None:
    w.me.is_admin = False
    assert (await w.say(command))[0] == replies.not_available()
    w.ctx.settings.device_signing_key = None
    assert (await w.say(command))[0] == replies.switched_off()


# --- /pc ---


async def test_pc_shows_each_pc_and_how_to_pause_it(w: World) -> None:
    await w.pc("Desk PC")
    await w.pc("Laptop", on=False)
    await w.pc("Old PC", paused=True)
    text, buttons = await w.say("/pc")
    assert text.splitlines()[:3] == ["Desk PC: on", "Laptop: offline", "Old PC: paused"]
    assert buttons is not None
    assert [b[0][0] for b in buttons] == ["Pause Desk PC", "Pause Laptop", "Resume Old PC"]


async def test_pc_with_none_says_how_to_connect_one(w: World) -> None:
    text, buttons = await w.say("/pc")
    assert (text, buttons) == (replies.no_pc("telegram"), None)


async def test_pause_and_resume(w: World) -> None:
    pc = await w.pc()
    _, buttons = await w.say("/pc")
    assert buttons is not None
    await w.tap(buttons[0][0][1], text="Desk PC: on")
    assert pc.paused
    _, text, buttons = w.tg.edits[-1]
    assert "Desk PC: paused" in text
    assert buttons is not None
    await w.tap(buttons[0][0][1], text=text)
    assert not pc.paused


async def test_what_is_always_allowed_can_be_seen_and_taken_back(w: World) -> None:
    action = await w.ask()
    await w.tap(f"pc:w:{action.id}")
    text, buttons = await w.say("/pc")
    assert "Always allowed: lock" in text
    assert buttons is not None
    [again] = [d for row in buttons for label, d in row if label.startswith("Ask")]
    await w.tap(again, text=text)
    assert w.store.grants == set()
    assert "Always allowed" not in w.tg.edits[-1][1]


async def test_a_stranger_cant_pause_my_pc(w: World) -> None:
    pc = await w.pc()
    await w.tap(f"pc:p:{pc.id}", by=STRANGER)
    assert not pc.paused


# --- the question ---


async def test_approve_runs_it_once(w: World) -> None:
    action = await w.ask()
    await w.tap(f"pc:a:{action.id}")
    assert action.status == "approved"
    assert w.tg.edits == [(9, replies.approved(action), None)]
    await w.tap(f"pc:a:{action.id}")
    await w.tap(f"pc:d:{action.id}")
    assert action.status == "approved"
    assert len(w.tg.edits) == 1  # the result may be there by now: leave it alone


async def test_deny(w: World) -> None:
    action = await w.ask()
    await w.tap(f"pc:d:{action.id}")
    assert action.status == "denied"
    assert w.tg.edits[-1][1] == replies.denied(action)


async def test_always_says_so_and_then_doesnt_ask(w: World) -> None:
    action = await w.ask(OpenApp(name="Spotify"))
    await w.tap(f"pc:w:{action.id}")
    assert replies.always() in w.tg.edits[-1][1]
    assert (await w.ask(OpenApp(name="Spotify"))).status == "approved"
    assert (await w.ask(OpenApp(name="Steam"))).status == "pending"


async def test_another_accounts_tap_does_nothing(w: World) -> None:
    action = await w.ask()
    await w.tap(f"pc:a:{action.id}", by=STRANGER)
    await w.tap(f"pc:a:{action.id}", by=999)  # no account at all
    assert action.status == "pending"


async def test_offline_by_now_keeps_the_question(w: World) -> None:
    action = await w.ask()
    await presence.set_offline(w.ctx.redis, w.ctx.keys, action.device_id)
    await w.tap(f"pc:a:{action.id}")
    assert action.status == "pending"
    assert w.tg.edits == []
    assert w.tg.sent[-1][0] == replies.offline("Desk PC")


async def test_an_expired_question_says_so(w: World) -> None:
    action = await w.ask()
    action.expires_at = NOW - timedelta(seconds=1)
    await w.tap(f"pc:a:{action.id}")
    assert w.tg.edits[-1][1] == replies.expired()


async def test_a_message_too_old_to_edit_is_answered_below(w: World) -> None:
    action = await w.ask()
    w.tg.too_old = True
    await w.tap(f"pc:d:{action.id}")
    assert w.tg.sent[-1][0] == replies.denied(action)


@pytest.mark.parametrize("data", ["pc:", "pc:a:", "pc:a:nope", "pc:z:1", "pc:n:x", "pc:p:x"])
async def test_broken_buttons_are_ignored(w: World, data: str) -> None:
    await w.tap(data)
    assert (w.tg.sent, w.tg.edits) == ([], [])


def test_every_button_fits_telegrams_64_bytes() -> None:
    rows = desktop_buttons.ask_buttons(uuid4(), always=True)
    rows += desktop_buttons.number_buttons("ABCD-EFGH", ["10", "20", "30"])
    assert all(len(data.encode()) <= 64 for row in rows for _, data in row)


# --- the reply that carries the question ---


async def test_the_question_gets_its_buttons_and_its_place_is_kept(w: World) -> None:
    await w.pc()
    action = await w.ask()

    class Chat:
        async def turn(self, *_a: Any, **_kw: Any) -> AsyncIterator[TurnEvent]:
            offered: Any = {
                "type": "desktop",
                "action_id": str(action.id),
                "label": action.summary,
                "always": True,
            }
            yield TurnDone("m1", "full", replies.ask(action), actions=(offered,))

    w.chat = Chat()
    _, buttons = await w.say("lock my pc", update_id=5)
    assert buttons == desktop_buttons.ask_buttons(action.id, always=True)
    assert action.message_id == 101


async def test_what_already_runs_has_no_buttons(w: World) -> None:
    action = await w.ask(Volume(op="mute"))

    class Chat:
        async def turn(self, *_a: Any, **_kw: Any) -> AsyncIterator[TurnEvent]:
            offered: Any = {
                "type": "desktop",
                "action_id": str(action.id),
                "label": "x",
                "always": None,
            }
            yield TurnDone("m1", "full", "OK", actions=(offered,))

    w.chat = Chat()
    _, buttons = await w.say("mute", update_id=6)
    assert buttons is None
    assert action.message_id is not None
