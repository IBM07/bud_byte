"""Forgetting: the buddy can't read the old chat any more, offers the right buttons, and never
claims to have deleted something (live issues 21 and 29)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from itertools import count
from types import SimpleNamespace
from typing import Any, cast
from uuid import UUID, uuid4

import fakeredis
import pytest
from langgraph.checkpoint.memory import InMemorySaver

from budbyte_api.chat.forget import forget_memories
from budbyte_api.chat.service import ChatService, TurnBusy
from budbyte_api.graphs import Graph, Route, TurnDelta, TurnDone, build_graph
from budbyte_api.graphs.forget_reply import (
    ASK,
    claims_forgotten,
    ends_pointing,
    forget_reply,
    points_back,
)
from budbyte_api.graphs.state import readable
from budbyte_api.memory.service import MemoryService
from budbyte_api.memory.types import MemoryView, Recalled
from budbyte_api.queue import MAX_ATTEMPTS, Consumer, Lane, enqueue
from budbyte_api.redis_keys import RedisKeys
from budbyte_api.worker import handle_job, process_one
from tests.test_graph import CANARY, FakeGateway

USER = uuid4()
T0 = datetime(2026, 12, 29, 10, 0, tzinfo=UTC)


def _view(content: str) -> MemoryView:
    return MemoryView(
        uuid4(), "fact", content, "trusted", "web", False, 0.7, 0, T0, None, 0.5, True
    )


class Memory:
    """Finds a memory when the query shares a word of four letters or more with it."""

    def __init__(self, *contents: str) -> None:
        self.rows = {v.id: v for v in map(_view, contents)}
        self.queries: list[str] = []
        self.log: list[str] = []
        self.profile = ""
        self.profiles = self
        self.episodes = self
        self.cleared: list[datetime] = []
        self.first: datetime | None = None  # when an older version was saved

    async def get(self, _user: UUID) -> Any:
        return type("V", (), {"markdown": self.profile})()

    async def drop_summaries(self, _user: UUID, *, since: datetime) -> None:
        self.cleared.append(since)
        self.log.append("summaries")

    async def first_saved(self, _user: UUID, ids: list[UUID]) -> datetime | None:
        return self.first or T0

    async def recall(self, _user: UUID, query: str, **_kw: Any) -> list[Recalled]:
        self.queries.append(query)
        words = {w.strip(".,?!").lower() for w in query.split() if len(w) >= 4}
        return [
            Recalled(v.id, v.kind, v.content, v.trust, "web", False, T0, None, 1.0, 0.5, 0.8)
            for v in self.rows.values()
            if words & {w.lower() for w in v.content.split()}
        ]

    async def ambient(self, _user: UUID, _text: str) -> list[Recalled]:
        return []

    async def find(self, _user: UUID, ids: list[UUID]) -> list[MemoryView]:
        return [self.rows[i] for i in ids if i in self.rows]

    async def forget(self, _user: UUID, ids: list[UUID]) -> int:
        self.log.append("deleted")
        return len([self.rows.pop(i) for i in ids if i in self.rows])


class Buddy:
    """A whole chat: the real graph and ChatService with a scripted AI and a fake memory."""

    def __init__(self, redis: Any, keys: RedisKeys, memory: Memory) -> None:
        self.gw, self.memory = FakeGateway(), memory
        ticks, ids = count(), count()
        self.now: Callable[[], datetime] = lambda: T0 + timedelta(seconds=next(ticks))
        self.graph: Graph = build_graph(
            self.gw,
            InMemorySaver(),
            canary=CANARY,
            clock=self.now,
            new_id=lambda: f"b{next(ids)}",
            memory=cast(MemoryService, memory),
        )
        self.redis, self.keys = redis, keys
        self.chat = ChatService(self.graph, redis, keys, now=self.now)

    async def say(self, text: str, intent: str, *reply: str) -> tuple[TurnDone, str]:
        self.gw.route = Route.model_validate({"intent": intent, "confidence": 0.9})
        self.gw.replies = [list(reply)] if reply else []
        self.gw.requests.clear()
        events = [e async for e in self.chat.turn(str(USER), "web", text)]
        done = events[-1]
        assert isinstance(done, TurnDone)
        return done, "".join(e.text for e in events if isinstance(e, TurnDelta))

    def seen_by_ai(self) -> str:
        return "\n".join(str(m["content"]) for r in self.gw.requests for m in r.messages)

    async def forget(self, *ids: UUID) -> int:
        return await forget_memories(self.chat, cast(MemoryService, self.memory), USER, list(ids))


@pytest.fixture
def make(fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys) -> Callable[..., Buddy]:
    return lambda *contents: Buddy(fake_redis, keys, Memory(*contents))


def _ids(done: TurnDone) -> set[str]:
    return {a["memory_id"] for a in done.actions if a["type"] == "forget"}


# --- the old chat is hidden from every AI ---------------------------------------------------


async def test_after_forgetting_no_ai_sees_the_old_messages(make: Callable[..., Buddy]) -> None:
    b = make("Locker number is 42")
    await b.say("remember my locker number is 42", "chat", "Your locker number is 42.")
    [row] = b.memory.rows
    assert await b.forget(row) == 1
    await b.say("what is my locker number?", "memory_recall", "I don't have that.")
    assert len(b.gw.requests) == 2  # router and reply
    assert "42" not in b.seen_by_ai()
    shown = " ".join(t["text"] for t in await b.chat.history(str(USER)))
    assert "42" in shown  # still on screen
    for_ai = await b.chat.history(str(USER), readable_only=True)
    assert "42" not in " ".join(t["text"] for t in for_ai)


async def test_the_next_messages_are_readable_again(make: Callable[..., Buddy]) -> None:
    b = make("Locker number is 42")
    await b.say("hello", "chat")
    await b.forget(*b.memory.rows)
    await b.say("my bag is blue", "chat")
    await b.say("what colour?", "chat")
    assert "my bag is blue" in b.seen_by_ai()


async def test_summaries_from_when_the_fact_was_saved_are_dropped(
    make: Callable[..., Buddy],
) -> None:
    b = make("Locker number is 42")
    await b.say("hello", "chat")
    await b.forget(*b.memory.rows)
    assert b.memory.cleared == [T0]
    # The memory goes last: whatever fails before it, trying again finds it and does the rest.
    assert b.memory.log == ["summaries", "deleted"]


async def test_summaries_of_an_older_version_are_dropped_too(make: Callable[..., Buddy]) -> None:
    b = make("Lives in York")
    b.memory.first = T0 - timedelta(days=60)
    await b.forget(*b.memory.rows)
    assert b.memory.cleared == [T0 - timedelta(days=60)]


async def test_forgetting_something_that_is_gone_hides_nothing(make: Callable[..., Buddy]) -> None:
    b = make()
    await b.say("my bag is blue", "chat")
    assert await b.forget(uuid4()) == 0
    await b.say("what colour?", "chat")
    assert "my bag is blue" in b.seen_by_ai()


async def test_forgetting_works_before_any_chat(make: Callable[..., Buddy]) -> None:
    b = make("Locker number is 42")
    assert await b.forget(*b.memory.rows) == 1
    done, _ = await b.say("hello", "chat", "hi")
    assert done.text == "hi"


async def test_the_worker_finishes_a_delete_the_page_could_not_wait_for(
    make: Callable[..., Buddy],
) -> None:
    b = make("Locker number is 42")
    [row] = b.memory.rows
    b.chat.memory = cast(MemoryService, b.memory)
    ctx = cast(Any, SimpleNamespace(redis=b.redis, keys=b.keys))
    job = {"type": "memory.forget", "user_id": str(USER), "id": str(row)}
    await handle_job(job, ctx=ctx, chat=b.chat)
    assert b.memory.rows == {}


async def test_a_delete_that_meets_a_long_reply_waits_in_line(
    make: Callable[..., Buddy], monkeypatch: pytest.MonkeyPatch
) -> None:
    b = make("Locker number is 42")
    [row] = b.memory.rows
    b.chat.memory = cast(MemoryService, b.memory)
    monkeypatch.setattr("budbyte_api.chat.service.HIDE_WAIT_S", 0.0)
    ctx = cast(Any, SimpleNamespace(redis=b.redis, keys=b.keys))
    consumer = Consumer(b.redis, b.keys, "w1")
    await b.redis.set(b.keys.turn_lock(str(USER)), "someone else")
    job = {"type": "memory.forget", "user_id": str(USER), "id": str(row)}
    await enqueue(b.redis, b.keys, Lane.INGEST, job)

    async def run() -> None:
        await process_one(
            consumer, handler=lambda j: handle_job(j, ctx=ctx, chat=b.chat), block_seconds=0.01
        )

    for _ in range(MAX_ATTEMPTS + 2):
        await run()
    assert list(b.memory.rows) == [row]
    await b.redis.delete(b.keys.turn_lock(str(USER)))
    await run()
    assert b.memory.rows == {}


async def test_nothing_is_deleted_while_a_reply_is_running(
    make: Callable[..., Buddy], monkeypatch: pytest.MonkeyPatch
) -> None:
    b = make("Locker number is 42")
    await b.redis.set(b.keys.turn_lock(str(USER)), "someone else")
    monkeypatch.setattr("budbyte_api.chat.service.HIDE_WAIT_S", 0.0)
    with pytest.raises(TurnBusy):
        await b.forget(*b.memory.rows)
    assert b.memory.log == []


def test_readable_compares_moments_not_text() -> None:
    turn: Any = {"id": "a", "role": "user", "text": "x", "channel": "web"}
    turns: Any = [
        {**turn, "at": "2026-12-29T10:00:00+00:00"},
        {**turn, "at": "2026-12-29T16:30:00+05:30"},
    ]
    assert readable(turns, None) == turns
    assert readable(turns, "2026-12-29T10:30:00+00:00") == turns[1:]


# --- the right buttons ----------------------------------------------------------------------


async def test_the_forget_reply_is_written_by_code(make: Callable[..., Buddy]) -> None:
    b = make("Locker number is 42", "Favourite tea is jasmine")
    done, streamed = await b.say("forget my locker number", "memory_forget", "I've removed it!")
    assert not b.gw.by_task("agent")
    assert streamed == done.text
    assert "Locker number is 42" in done.text
    assert "removed" not in done.text
    assert len(_ids(done)) == 1


async def test_forget_it_means_what_was_just_talked_about(make: Callable[..., Buddy]) -> None:
    b = make("Locker number is 42", "Favourite tea is jasmine")
    await b.say("what's my favourite tea?", "memory_recall", "Your favourite tea is jasmine.")
    done, _ = await b.say("please forget it", "memory_forget")
    tea = next(v for v in b.memory.rows.values() if "jasmine" in v.content)
    assert _ids(done) == {str(tea.id)}


@pytest.mark.parametrize(
    "text",
    ["alright forget this", "hey, cool, forget that!", "righty scrap that", "hmm bin it please"],
)
async def test_other_ways_to_say_forget_this(make: Callable[..., Buddy], text: str) -> None:
    # Live issue 34: "ok forget this" worked, "alright forget this" did not.
    b = make("Locker number is 42", "Favourite tea is jasmine")
    await b.say("what is my locker no", "memory_recall", "Your locker number is 42.")
    done, _ = await b.say(text, "memory_forget")
    locker = next(v for v in b.memory.rows.values() if "42" in v.content)
    assert _ids(done) == {str(locker.id)}


async def test_unknown_words_before_that_offer_the_open_buttons_again(
    make: Callable[..., Buddy],
) -> None:
    b = make("Locker number is 42", "Locker colour is red")
    first, _ = await b.say("forget the locker thing", "memory_forget")
    again, _ = await b.say("righty scrap those", "memory_forget")
    assert len(_ids(first)) == 2
    assert _ids(again) == _ids(first)


async def test_what_the_words_name_wins_over_what_was_just_said(
    make: Callable[..., Buddy],
) -> None:
    b = make("Locker number is 42", "Favourite tea is jasmine")
    await b.say("what is my locker no", "memory_recall", "Your locker number is 42.")
    done, _ = await b.say("the jasmine thing, scrap that", "memory_forget")
    tea = next(v for v in b.memory.rows.values() if "jasmine" in v.content)
    assert _ids(done) == {str(tea.id)}


async def test_both_offers_the_same_buttons_again(make: Callable[..., Buddy]) -> None:
    b = make("Locker number is 42", "Locker colour is red")
    first, _ = await b.say("forget the locker thing", "memory_forget")
    again, _ = await b.say("both", "memory_forget")
    assert len(_ids(first)) == 2
    assert _ids(again) == _ids(first)


async def test_an_unknown_thing_is_not_guessed_from_the_last_messages(
    make: Callable[..., Buddy],
) -> None:
    b = make("Favourite tea is jasmine")
    await b.say("what's my favourite tea?", "memory_recall", "Your favourite tea is jasmine.")
    gone, _ = await b.say("forget my gym code", "memory_forget")
    assert gone.text == ASK
    await b.say("what's my favourite tea?", "memory_recall", "Your favourite tea is jasmine.")
    done, _ = await b.say("forget what I said about Paris", "memory_forget")
    assert done.text == ASK
    assert done.actions == ()


async def test_the_answer_to_which_one_gets_a_button(make: Callable[..., Buddy]) -> None:
    b = make("Favourite tea is jasmine")
    asked, _ = await b.say("forget it", "memory_forget")
    assert asked.text == ASK
    done, _ = await b.say("the jasmine one", "chat", "Jasmine is lovely.")
    assert len(_ids(done)) == 1
    assert done.memory_mode == "forget"  # so the background step doesn't save it again


async def test_the_profile_is_mentioned_when_it_holds_the_fact(
    make: Callable[..., Buddy],
) -> None:
    b = make("Favourite tea is jasmine")
    b.memory.profile = "## Likes\n- favourite tea: jasmine\n"
    done, _ = await b.say("forget my favourite tea", "memory_forget")
    assert "profile" in done.text


async def test_the_end_of_a_long_profile_is_read_too(make: Callable[..., Buddy]) -> None:
    b = make("Favourite tea is jasmine")
    b.memory.profile = "- filler line\n" * 250 + "- favourite tea: jasmine\n"
    assert 3500 < len(b.memory.profile) < 4000
    done, _ = await b.say("forget my favourite tea", "memory_forget")
    assert "profile" in done.text


# --- no false claims ------------------------------------------------------------------------


@pytest.mark.parametrize(
    "lie",
    [
        "I've removed both your locker number 42 and your favourite tea jasmine.",
        "I can't show a button here, but tell me which one and I'll remove it.",
        "I've set up two forget-buttons. Please tap the buttons to confirm.",
        "Done, your locker number has been deleted.",
    ],
)
async def test_a_false_claim_after_an_offer_becomes_real_buttons(
    make: Callable[..., Buddy], lie: str
) -> None:
    b = make("Locker number is 42", "Locker colour is red")
    offer, _ = await b.say("forget the locker thing", "memory_forget")
    done, streamed = await b.say("give me the buttons!", "memory_recall", lie[:10], lie[10:])
    assert streamed == done.text != lie
    assert _ids(done) == _ids(offer)


async def test_an_ordinary_reply_after_an_offer_is_kept(make: Callable[..., Buddy]) -> None:
    b = make("Locker number is 42")
    await b.say("forget my locker number", "memory_forget")
    done, streamed = await b.say("how are you?", "chat", "Good, ", "thanks!")
    assert streamed == done.text == "Good, thanks!"
    assert done.actions == ()


async def test_a_new_subject_is_not_taken_for_something_to_forget(
    make: Callable[..., Buddy],
) -> None:
    b = make("Dentist is Khan")
    await b.say("forget my old bicycle", "memory_forget")
    done, _ = await b.say(
        "never mind, my dentist Khan moved to the Baker Street office", "chat", "Got it."
    )
    assert (done.text, _ids(done)) == ("Got it.", set())


async def test_replies_stream_as_usual_long_after_an_offer(make: Callable[..., Buddy]) -> None:
    b = make("Locker number is 42")
    await b.say("forget my locker number", "memory_forget")
    for _ in range(4):
        await b.say("ok", "chat", "ok")
    lie = "I removed the old paragraph for you."
    done, _ = await b.say("trim my email", "chat", lie)
    assert done.text == lie


def test_claims_and_harmless_sentences() -> None:
    assert claims_forgotten("I\u2019ve forgotten it.")
    assert claims_forgotten("Both were erased.")
    assert not claims_forgotten("Don't forget your umbrella!")
    assert not claims_forgotten("You forgot your umbrella.")
    assert claims_forgotten("They are gone now.")
    assert not claims_forgotten("Got it, I'll never forget that.")
    assert not claims_forgotten("It is not deleted yet.")
    assert not claims_forgotten("The milk is gone.")


@pytest.mark.parametrize(
    "text", ["please forget it", "both", "Forget both of them!", "delete that"]
)
def test_points_back(text: str) -> None:
    assert points_back(text)


@pytest.mark.parametrize("text", ["forget Paris", "forget my tea", "forget that Sam moved"])
def test_names_something(text: str) -> None:
    assert not points_back(text)


@pytest.mark.parametrize("text", ["righty scrap that", "nah bin it, thanks", "drop both of those"])
def test_ends_pointing(text: str) -> None:
    assert ends_pointing(text)


@pytest.mark.parametrize(
    "text",
    [
        "forget my gym code",
        "forget that Sam moved",
        "that",  # no request in it: `points_back` decides
        "forget the long story about my aunt and all that",
    ],
)
def test_does_not_end_pointing(text: str) -> None:
    assert not ends_pointing(text) or points_back(text)


def test_offer_wording() -> None:
    one = forget_reply(["Locker number is 42"])
    assert one.startswith('I have this saved: "Locker number is 42".')
    many = forget_reply(["a", "b"])
    assert "2 saved things" in many
    assert forget_reply([]) == ASK
