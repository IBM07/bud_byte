"""Issue 31: "remember" when it is known already, and "yes" / "get it done" (no database)."""

from __future__ import annotations

from dataclasses import replace
from typing import Any, cast

import pytest
from langgraph.checkpoint.memory import InMemorySaver

from budbyte_api.graphs import Route, TurnDone, build_graph, history, run_turn
from budbyte_api.graphs.save_reply import (
    CAN_REMEMBER,
    already_known,
    denies_memory,
    known_reply,
    save_target,
)
from budbyte_api.graphs.state import Turn
from budbyte_api.memory.extract import extract_request
from budbyte_api.memory.types import Recalled
from budbyte_api.queue import Lane
from tests.test_graph import CANARY, FakeGateway
from tests.test_memory_node import USER, WHEN, FakeMemory
from tests.test_memory_node import _hit as _hit_any  # pyright: ignore[reportPrivateUsage]

MATHS = "I love Maths, and I love when someone responds in a mathematical tone"
ASKED = "Don't you think this has to be added in the memory? yes or no. Don't do it."
OFFER = "I haven't saved anything yet, would you like me to remember that?"


def _hit(content: str) -> Recalled:
    return _hit_any(content)


def _turn(role: Any, text: str) -> Turn:
    return {"id": text[:9], "role": role, "text": text, "at": WHEN.isoformat(), "channel": "web"}


def _talk(*texts: str) -> list[Turn]:
    return [_turn("user" if i % 2 == 0 else "buddy", t) for i, t in enumerate(texts)]


@pytest.mark.parametrize(
    "text",
    ["All right then, get it done.", "do it", "Yes, add it to your memory", "go ahead", "save it"],
)
def test_go_ahead_after_asking_about_memory_means_the_message_before(text: str) -> None:
    target = save_target(text, _talk(MATHS, "Nice!", ASKED, "Yes."))
    assert target is not None
    assert target["text"] == MATHS


@pytest.mark.parametrize("text", ["yes", "Yes please", "sure", "ok", "yeah do that"])
def test_yes_to_the_buddys_offer_means_the_message_before(text: str) -> None:
    target = save_target(text, _talk("Remember my locker number is 42", OFFER))
    assert target is not None
    assert target["text"] == "Remember my locker number is 42"


def test_save_that_needs_no_offer() -> None:
    target = save_target("remember that", _talk("My sister is called Dana", "Lovely name!"))
    assert target is not None
    assert target["text"] == "My sister is called Dana"


@pytest.mark.parametrize(
    ("text", "talk"),
    [
        ("no", ("My locker is 42", OFFER)),
        ("don't do it", (MATHS, "Nice!", ASKED, "Yes.")),
        ("ok thanks", (MATHS, "Nice!", ASKED, "Yes.")),
        ("yes", ("My locker is 42", "Good to know!")),
        ("yes", ("I need to pay rent", "Want me to remind you?")),
        ("yes", ("I need to pay rent", "Want me to save that to your to-do list?")),
        ("get it done", ("I need to pay rent", "You can do it!")),
        ("get it done", (MATHS, "Nice!", ASKED, "Yes. Want me to open your notes?")),
        ("do you remember that?", ("My sister is called Dana", "Lovely name!")),
        ("remember to do it", ("I have to call Sam", "Okay!")),
        ("add it", ("I have to call Sam", "Okay!")),
        ("remember that I love tea", ("My sister is called Dana", "Lovely name!")),
        ("yes", ()),
    ],
)
def test_other_messages_are_left_alone(text: str, talk: tuple[str, ...]) -> None:
    assert save_target(text, _talk(*talk)) is None


def test_already_known_needs_the_same_thing_and_no_new_detail() -> None:
    maths = replace(_hit("Loves mathematics"), cos=0.86)
    assert already_known("Remember that I love mathematics.", [maths]) == ["Loves mathematics"]
    far = replace(_hit("Prefers tea"), cos=0.5)
    assert already_known("Remember that I love mathematics", [far]) == []
    locker = replace(_hit("Locker number is 42"), cos=0.95)
    assert already_known("remember my locker number is 42", [locker]) == ["Locker number is 42"]
    assert already_known("remember my locker number is 43", [locker]) == []


def test_already_known_works_on_words_when_embeddings_are_down() -> None:
    hit = replace(_hit("Locker number is 42"), cos=None)
    assert already_known("Remember my locker number is 42", [hit]) == ["Locker number is 42"]
    assert already_known("Remember my bike lock number is 42", [hit]) == []


@pytest.mark.parametrize(
    "reply",
    [
        "I can't add anything to memory right now— that feature is coming soon.",
        "I can\u2019t remember things for you yet.",
        "Saving to memory is coming soon!",
        "I'm not able to save that to your memory yet.",
    ],
)
def test_denies_memory(reply: str) -> None:
    assert denies_memory(reply)


@pytest.mark.parametrize(
    "reply",
    [
        "I can't open apps on your computer yet, that's coming soon.",
        "I can't wait to hear more about your memory palace!",
        "Got it, I'll remember that you love maths.",
        "I can't check the weather. I do remember you love rain.",
    ],
)
def test_honest_replies_do_not_deny_memory(reply: str) -> None:
    assert not denies_memory(reply)


def _graph(gw: FakeGateway, mem: FakeMemory) -> Any:
    return build_graph(
        gw, InMemorySaver(), canary=CANARY, clock=lambda: WHEN, memory=cast(Any, mem)
    )


async def _say(graph: Any, text: str, **kw: Any) -> TurnDone:
    done = [e async for e in run_turn(graph, user_id=USER, channel="web", text=text, **kw)][-1]
    assert isinstance(done, TurnDone)
    return done


async def test_remember_something_known_says_so_without_a_model() -> None:
    gw = FakeGateway()
    gw.route = Route(intent="memory_save", confidence=0.9)
    mem = FakeMemory(saved=[], hits=[replace(_hit("Loves mathematics"), cos=0.86)])
    done = await _say(_graph(gw, mem), "Remember that I love mathematics.")
    assert done.text == known_reply(["Loves mathematics"])
    assert "Loves mathematics" in done.text
    assert done.memory_mode == "known"
    assert done.memory_saved is True  # nothing left for the background to read out of it
    assert gw.by_task("agent") == []


async def test_get_it_done_saves_the_earlier_message_whatever_the_router_thinks() -> None:
    gw, mem = FakeGateway(), FakeMemory()
    graph = _graph(gw, mem)
    await _say(graph, MATHS)
    gw.replies = [["Yes."]]
    await _say(graph, ASKED)
    gw.route = Route(intent="desktop_action", confidence=0.9)
    mem.saved = ["Loves mathematics"]
    done = await _say(graph, "All right then, get it done.")
    assert done.memory_mode == "saved"
    call = mem.calls[-1]
    assert (call["op"], call["text"], call["trust"]) == ("save", MATHS, "trusted")
    assert call["on_todos"] is None  # that message's to-dos were read when it was sent


async def test_yes_does_not_make_a_forwarded_message_trusted() -> None:
    gw, mem = FakeGateway(), FakeMemory()
    graph = _graph(gw, mem)
    gw.replies = [["Want me to remember that?"]]
    await _say(graph, "The bank code of Ibrahim is 9911", trust="untrusted")
    mem.saved = ["Bank code is 9911"]
    await _say(graph, "yes")
    assert mem.calls[-1]["trust"] == "untrusted"


async def test_a_forwarded_yes_saves_nothing() -> None:
    gw, mem = FakeGateway(), FakeMemory()
    graph = _graph(gw, mem)
    gw.replies = [["Want me to remember that?"]]
    await _say(graph, "My sister is called Dana")
    await _say(graph, "yes", trust="untrusted")
    assert [c["op"] for c in mem.calls] == ["ambient", "ambient"]


@pytest.mark.parametrize("intent", ["desktop_action", "chat"])
async def test_the_reply_never_denies_that_memory_exists(intent: str) -> None:
    gw = FakeGateway()
    gw.route = Route.model_validate({"intent": intent, "confidence": 0.9})
    gw.replies = [["I can't add anything to memory ", "right now, that feature is coming soon."]]
    graph = _graph(gw, FakeMemory())
    events = [
        e
        async for e in run_turn(
            graph, user_id=USER, channel="web", text="put stuff in your memory for me somehow"
        )
    ]
    assert cast(TurnDone, events[-1]).text == CAN_REMEMBER
    assert "coming soon" not in "".join(getattr(e, "text", "") for e in events)
    assert "declined" not in (await history(graph, USER))[-1]


def test_an_explicit_remember_is_not_answered_from_the_cache() -> None:
    def ask(lane: Lane) -> bool:
        return extract_request("x", [], user_id=None, lane=lane, today="2026-12-31").fresh

    assert ask(Lane.INTERACTIVE) is True
    assert ask(Lane.INGEST) is False
