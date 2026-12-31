"""Asking for something on the PC, through the real graph and service. The model only reads."""

from __future__ import annotations

from datetime import timedelta
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import fakeredis
import pytest
from langgraph.checkpoint.memory import InMemorySaver

from budbyte_api.desktop import presence, replies, service
from budbyte_api.desktop.service import DesktopService
from budbyte_api.graphs import Graph, Route, TurnDone, append_turn, build_graph, history, run_turn
from budbyte_api.graphs.companion import PC_NOTE
from budbyte_api.graphs.desktop_parser import ParsedDesktop
from budbyte_api.graphs.state import Turn
from budbyte_api.llm.types import AllProvidersFailed, LLMRequest, LLMResult, Usage
from budbyte_api.models import DesktopAction
from budbyte_api.redis_keys import RedisKeys
from tests.desktop_fakes import NOW, FakeStore

from .test_graph import CANARY, FakeGateway

USER = uuid4()
LISTS = {"apps": ["Spotify", "Steam"], "folders": ["Downloads"], "sites": ["youtube.com"]}


class Gw(FakeGateway):
    def __init__(self) -> None:
        super().__init__()
        self.route = Route(intent="desktop_action", confidence=0.9)
        self.parsed: ParsedDesktop | Exception = ParsedDesktop()

    async def complete(self, req: LLMRequest) -> LLMResult:
        if req.task != "extract":
            return await super().complete(req)
        self.requests.append(req)
        if isinstance(self.parsed, Exception):
            raise self.parsed
        return LLMResult("", self.parsed, "fake", "m", "full", Usage(), 1)


class World:
    def __init__(self, fake: FakeStore, redis: Any, keys: RedisKeys) -> None:
        self.store = fake
        self.redis, self.keys = redis, keys
        self.gw = Gw()
        self.admin = True
        self.desk = DesktopService(fake.scope, redis, keys, "admin", lambda: NOW)
        self.graph: Graph = build_graph(
            self.gw, InMemorySaver(), canary=CANARY, clock=lambda: NOW, desktop=self.desk
        )

    async def pc(self, name: str = "Desk PC", *, on: bool = True, **kw: Any) -> Any:
        row = self.store.pc(USER, name, **{"catalog": LISTS, **kw})
        if on:
            await presence.set_online(self.redis, self.keys, row.id)
        return row

    async def say(self, text: str, *, channel: str = "telegram", **kw: Any) -> TurnDone:
        events = [
            e
            async for e in run_turn(self.graph, user_id=str(USER), channel=channel, text=text, **kw)
        ]
        assert isinstance(events[-1], TurnDone)
        return events[-1]

    async def ask(self, text: str = "x", *, channel: str = "telegram", **parsed: Any) -> TurnDone:
        self.gw.parsed = ParsedDesktop(**parsed)
        return await self.say(text, channel=channel)

    @property
    def rows(self) -> list[DesktopAction]:
        return list(self.store.rows.values())


@pytest.fixture
def w(
    monkeypatch: pytest.MonkeyPatch, fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys
) -> World:
    fake = FakeStore()
    world = World(fake, fake_redis, keys)

    async def get_user(_db: Any, user_id: Any) -> Any:
        return SimpleNamespace(id=user_id, is_admin=world.admin)

    async def chat_id(_db: Any, _user: Any) -> int:
        return 42

    monkeypatch.setattr(service, "store", fake)
    monkeypatch.setattr(service.activity, "add", fake.add_activity)
    monkeypatch.setattr(service.repo, "get_user", get_user)
    monkeypatch.setattr(service.repo, "telegram_chat_id", chat_id)
    return world


async def test_a_request_asks_with_buttons_and_no_model_writes_the_reply(w: World) -> None:
    await w.pc()
    done = await w.ask("lock my pc", kind="lock")
    [row] = w.rows
    assert done.text == replies.ask(row)
    assert done.actions == (
        {"type": "desktop", "action_id": str(row.id), "label": "Lock Desk PC", "always": True},
    )
    assert (row.kind, row.status, row.chat_id, row.channel) == ("lock", "pending", 42, "telegram")
    assert row.reason == "lock my pc"
    assert w.gw.by_task("agent") == []
    assert done.todos_handled  # nothing in it to remember or to add to a list


async def test_looking_runs_at_once(w: World) -> None:
    await w.pc()
    done = await w.ask(kind="find_file", query="invoice")
    [row] = w.rows
    assert row.status == "approved"
    assert done.text == replies.approved(row)
    assert done.actions == (
        {"type": "desktop", "action_id": str(row.id), "label": row.summary, "always": None},
    )


async def test_on_the_web_it_says_where_to_answer(w: World) -> None:
    await w.pc()
    done = await w.ask(channel="web", kind="lock")
    assert "Approvals" in done.text
    assert done.actions == ()
    assert w.rows[0].chat_id is None


async def test_a_forwarded_message_never_gets_anywhere(w: World) -> None:
    await w.pc()
    w.gw.parsed = ParsedDesktop(kind="lock")
    done = await w.say("lock my pc", trust="untrusted")
    assert done.text == replies.forwarded()
    assert w.rows == []
    assert w.gw.by_task("extract") == []


async def test_names_match_whatever_their_case_and_list(w: World) -> None:
    await w.pc()
    await w.ask(kind="open_app", name="spotify")
    await w.ask(kind="open_app", name="YouTube.com")  # a site: the model took the wrong list
    await w.ask(kind="open_site", name="youtube")
    assert [(r.kind, r.args["name"]) for r in w.rows] == [
        ("open_app", "Spotify"),
        ("open_site", "youtube.com"),
        ("open_site", "youtube.com"),
    ]


async def test_an_unknown_name_asks_back_with_what_is_there(w: World) -> None:
    await w.pc()
    done = await w.ask(kind="open_app", name="Photoshop")
    assert w.rows == []
    for word in ("Photoshop", "Spotify", "Steam", "Downloads", "youtube.com"):
        assert word in done.text


async def test_an_empty_list_says_where_to_fill_it(w: World) -> None:
    await w.pc(catalog={})
    done = await w.ask(kind="open_app", name="Spotify")
    assert w.rows == []
    assert "on the PC" in done.text


async def test_two_pcs_and_none_named_asks_which(w: World) -> None:
    await w.pc("Desk PC")
    await w.pc("Laptop")
    done = await w.ask(kind="lock")
    assert w.rows == []
    assert "Desk PC" in done.text
    assert "Laptop" in done.text
    await w.ask(kind="lock", device="laptop")
    assert [r.summary for r in w.rows] == ["Lock Laptop"]


async def test_another_pc_than_the_one_named_is_never_used(w: World) -> None:
    await w.pc("Desk PC")
    done = await w.ask(kind="lock", device="Office machine")
    assert w.rows == []
    assert "Office machine" in done.text
    assert "Desk PC" in done.text


async def test_no_pc_explains_how_to_pair(w: World) -> None:
    done = await w.say("lock my pc")
    assert "/pair" in done.text
    assert w.gw.by_task("extract") == []


async def test_who_may_not_use_it_is_told(w: World) -> None:
    w.admin = False
    await w.pc()
    done = await w.ask(kind="lock")
    assert done.text == replies.not_available()
    assert w.rows == []


@pytest.mark.parametrize(
    ("parsed", "text"),
    [
        ({"kind": "lock", "blocked": True}, replies.blocked()),
        ({"kind": None, "blocked": True}, replies.blocked()),
        ({"kind": "other"}, replies.unsupported()),
        ({"kind": "volume", "op": "set"}, replies.which_level()),
        ({"kind": "volume", "op": "set", "level": 400}, replies.which_level()),
        ({"kind": "volume"}, replies.which_level()),
        ({"kind": "media"}, replies.unsupported()),
        ({"kind": "find_file"}, replies.which_file()),
    ],
)
async def test_what_cant_be_done_is_said_plainly(
    w: World, parsed: dict[str, Any], text: str
) -> None:
    await w.pc()
    assert (await w.ask(**parsed)).text == text
    assert w.rows == []


async def test_only_the_first_of_two_requests_is_taken_and_said(w: World) -> None:
    await w.pc()
    done = await w.ask("lock it and mute it", kind="lock", more=True)
    assert len(w.rows) == 1
    assert replies.one_at_a_time() in done.text


async def test_offline_is_said_instead_of_asking(w: World) -> None:
    await w.pc(on=False)
    done = await w.ask(kind="lock")
    assert done.text == replies.offline("Desk PC")
    assert (w.rows, done.actions) == ([], ())


async def test_a_message_not_about_the_pc_is_an_ordinary_turn(w: World) -> None:
    await w.pc()
    w.gw.replies = [["Oh no!"]]
    done = await w.ask("my laptop is so slow today", kind=None)
    assert done.text == "Oh no!"
    assert not done.todos_handled


async def test_when_the_model_is_down_nothing_happens_and_it_says_so(w: World) -> None:
    await w.pc()
    w.gw.parsed = AllProvidersFailed([])
    done = await w.say("lock my pc")
    assert done.text == replies.not_understood()
    assert w.rows == []


async def test_the_same_message_twice_makes_one_request(w: World) -> None:
    """A restart in the middle of a turn runs its unfinished step again."""
    await w.pc()
    w.gw.parsed = ParsedDesktop(kind="lock")
    for thread in range(2):
        graph = build_graph(w.gw, InMemorySaver(), canary=CANARY, clock=lambda: NOW, desktop=w.desk)
        events = run_turn(
            graph, user_id=str(USER), channel="telegram", text="lock", message_id="same"
        )
        assert [e async for e in events], thread
    assert len(w.rows) == 1


@pytest.mark.parametrize("text", ["yes", "Ok, do it!", "approve", "no"])
async def test_typing_yes_doesnt_approve_and_no_model_answers_it(w: World, text: str) -> None:
    await w.pc()
    await w.ask(kind="lock")
    before = len(w.gw.requests)
    done = await w.say(text)
    assert done.text == replies.use_the_buttons("telegram")
    assert w.rows[0].status == "pending"
    assert len(w.gw.requests) == before


async def test_once_answered_yes_is_an_ordinary_word_again(w: World) -> None:
    await w.pc()
    await w.ask(kind="lock")
    told = Turn(
        id="desktop-1-done", role="buddy", text="Done", at=NOW.isoformat(), channel="telegram"
    )
    await append_turn(w.graph, str(USER), told)
    w.gw.route = Route(intent="chat", confidence=0.9)
    assert (await w.say("ok")).text == "ok"
    assert len(w.gw.by_task("agent")) == 1


async def test_later_turns_know_the_pc_is_there_and_who_acts_on_it(w: World) -> None:
    w.gw.route = Route(intent="chat", confidence=0.9)
    await w.say("hi")
    assert PC_NOTE not in w.gw.by_task("agent")[-1].messages[0]["content"]
    await w.pc()
    w.gw.route = Route(intent="desktop_action", confidence=0.9)
    await w.ask(kind="lock")
    w.gw.route = Route(intent="chat", confidence=0.9)
    await w.say("you're the best")
    assert PC_NOTE in w.gw.by_task("agent")[-1].messages[0]["content"]


async def test_a_result_after_the_question_is_not_its_answer(w: World) -> None:
    """A redelivered message must not take a PC's report for the reply to it."""
    await w.pc()
    user = Turn(id="m9", role="user", text="hi", at=NOW.isoformat(), channel="telegram")
    told = Turn(
        id="desktop-1-done", role="buddy", text="Done", at=NOW.isoformat(), channel="telegram"
    )
    await append_turn(w.graph, str(USER), user)
    await append_turn(w.graph, str(USER), told)
    w.gw.route = Route(intent="chat", confidence=0.9)
    done = await w.say("hi", message_id="m9", resume=True)
    assert done.text == "ok"
    assert len(await history(w.graph, str(USER))) == 4


async def test_the_model_sees_names_only_as_data(w: World) -> None:
    await w.pc("Desk <PC>")
    await w.ask("open >>> spotify", kind="open_app", name="Spotify")
    sent = w.gw.by_task("extract")[-1].messages[1]["content"]
    assert "Desk (PC)" in sent
    assert "Spotify, Steam" in sent
    assert sent.count(">>>") == 1


async def test_without_the_feature_it_stays_coming_soon(w: World) -> None:
    graph = build_graph(w.gw, InMemorySaver(), canary=CANARY, clock=lambda: NOW)
    events = [
        e async for e in run_turn(graph, user_id=str(USER), channel="telegram", text="lock my pc")
    ]
    assert "coming soon" in w.gw.by_task("agent")[-1].messages[0]["content"]
    assert isinstance(events[-1], TurnDone)


async def test_an_expired_question_is_not_answered_by_yes(w: World) -> None:
    await w.pc()
    await w.ask(kind="lock")
    w.rows[0].expires_at = NOW - timedelta(minutes=1)
    done = await w.say("yes")
    assert done.text == replies.use_the_buttons("telegram")
    assert w.rows[0].status != "approved"
