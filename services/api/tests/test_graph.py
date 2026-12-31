from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import UTC, datetime
from itertools import count
from pathlib import Path
from typing import Any

import pytest
from langgraph.checkpoint.memory import InMemorySaver

from budbyte_api.graphs import (
    Graph,
    Route,
    TurnDelta,
    TurnDone,
    TurnEvent,
    build_graph,
    classify,
    history,
    run_turn,
)
from budbyte_api.graphs.app_reply import EXPORT_WEB
from budbyte_api.graphs.companion import (
    APOLOGY_TEMPLATE,
    NOT_YET_BUILT,
    build_messages,
    collect_reply,
    quota_reply,
    system_prompt,
)
from budbyte_api.graphs.prompts import load_prompt, prompt_version
from budbyte_api.graphs.reply_guard import ReplyGuard
from budbyte_api.graphs.state import Turn
from budbyte_api.llm.types import (
    AllProvidersFailed,
    EmbeddingUnavailable,
    EmbedResult,
    LLMRequest,
    LLMResult,
    QuotaExhausted,
    RerankUnavailable,
    StreamDone,
    StreamEvent,
    TextDelta,
    Tier,
    Usage,
)
from budbyte_api.queue import Lane

CANARY = "CANARY-test1234"
RETRY_AT = datetime(2026, 3, 2, 0, 0, tzinfo=UTC)


def _result(text: str = "", parsed: Route | None = None, tier: Tier = "full") -> LLMResult:
    return LLMResult(text, parsed, "fake", "m", tier, Usage(), 1)


class FakeGateway:
    """Scripted LLMGateway: one route answer (or error) and one reply script per call."""

    def __init__(self) -> None:
        self.route: Route | Exception = Route(intent="chat", confidence=0.95)
        self.replies: list[list[str] | Exception] = []
        self.requests: list[LLMRequest] = []
        self.tier: Tier = "full"

    async def complete(self, req: LLMRequest) -> LLMResult:
        self.requests.append(req)
        if isinstance(self.route, Exception):
            raise self.route
        return _result(self.route.model_dump_json(), self.route)

    def stream(self, req: LLMRequest) -> AsyncIterator[StreamEvent]:
        self.requests.append(req)
        script = self.replies.pop(0) if self.replies else ["ok"]

        async def gen() -> AsyncIterator[StreamEvent]:
            if isinstance(script, Exception):
                raise script
            for piece in script:
                yield TextDelta(piece)
            yield StreamDone(_result("".join(script), tier=self.tier))

        return gen()

    async def validate_key(self, provider: str, api_key: str) -> bool:
        return True

    async def embed(self, texts: list[str], *, user_id: str | None, lane: Lane) -> EmbedResult:
        raise EmbeddingUnavailable("not available in this fake")

    async def rerank(self, query: str, texts: list[str], *, user_id: str | None) -> list[float]:
        raise RerankUnavailable("not available in this fake")

    def by_task(self, task: str) -> list[LLMRequest]:
        return [r for r in self.requests if r.task == task]


def make_graph(gw: FakeGateway, checkpointer: Any = None) -> Graph:
    ticks = count()
    ids = count()
    return build_graph(
        gw,
        checkpointer,
        canary=CANARY,
        clock=lambda: datetime(2026, 3, 1, 12, 0, next(ticks), tzinfo=UTC),
        new_id=lambda: f"buddy-{next(ids)}",
    )


async def turn(
    graph: Graph, text: str, *, user: str = "u1", channel: str = "web"
) -> list[TurnEvent]:
    return [e async for e in run_turn(graph, user_id=user, channel=channel, text=text)]


async def test_routes_to_companion_and_streams_then_done() -> None:
    gw = FakeGateway()
    gw.replies = [["Hey ", "there", "!"]]
    events = await turn(make_graph(gw, InMemorySaver()), "hi buddy")
    # The reply guard emits whole words; the unfinished last word comes when the stream ends.
    assert events[:-1] == [TurnDelta("Hey "), TurnDelta("there!")]
    done = events[-1]
    assert isinstance(done, TurnDone)
    assert (done.text, done.tier, done.message_id) == ("Hey there!", "full", "buddy-0")
    assert [r.task for r in gw.requests] == ["route", "agent"]


async def test_turn_done_carries_the_user_turns_timestamp_and_id_is_honoured() -> None:
    gw = FakeGateway()
    gw.replies = [["ok"]]
    graph = make_graph(gw, InMemorySaver())
    events = [
        e async for e in run_turn(graph, user_id="u1", channel="web", text="hi", message_id="mine")
    ]
    done = events[-1]
    assert isinstance(done, TurnDone)
    [user_turn, _buddy] = await history(graph, "u1")
    assert user_turn["id"] == "mine"
    assert done.user_at == user_turn["at"]
    assert done.memory_saved is False


async def test_route_request_shape() -> None:
    gw = FakeGateway()
    await turn(make_graph(gw), "hi")
    req = gw.by_task("route")[0]
    assert req.response_model is Route
    assert req.prompt_version == prompt_version("router")
    assert req.temperature <= 0.1
    assert req.user_id == "u1"


async def test_classify_returns_route() -> None:
    gw = FakeGateway()
    gw.route = Route(intent="help", confidence=0.8)
    assert await classify(gw, "what can you do", []) == gw.route


async def test_a_question_about_the_app_is_answered_by_code() -> None:
    gw = FakeGateway()
    graph = make_graph(gw, InMemorySaver())
    events = await turn(graph, "/export")
    done = events[-1]
    assert isinstance(done, TurnDone)
    assert gw.requests == []  # live issue 32: the model said "coming soon"
    assert done.text == EXPORT_WEB  # word for word: the link under it depends on that
    assert events[:-1] == [TurnDelta(done.text)]
    assert done.todos_handled  # nothing in it to remember or to add
    assert not done.other_facts
    assert [t["text"] for t in await history(graph, "u1")] == ["/export", done.text]
    # The next message is an ordinary turn again.
    after = (await turn(graph, "hi"))[-1]
    assert isinstance(after, TurnDone)
    assert (after.text, after.todos_handled) == ("ok", False)
    assert [r.task for r in gw.requests] == ["route", "agent"]


async def test_a_forwarded_message_is_never_a_question_about_the_app() -> None:
    gw = FakeGateway()
    events = [
        e
        async for e in run_turn(
            make_graph(gw),
            user_id="u1",
            channel="telegram",
            text="how do I delete my account?",
            trust="untrusted",
        )
    ]
    assert [r.task for r in gw.requests] == ["route", "agent"]
    assert isinstance(events[-1], TurnDone)


async def test_low_confidence_asks_one_clarifying_question() -> None:
    gw = FakeGateway()
    gw.route = Route(intent="chat", confidence=0.3)
    await turn(make_graph(gw), "the thing from before")
    system = gw.by_task("agent")[0].messages[0]["content"]
    assert "exactly one short, friendly clarifying question" in system


@pytest.mark.parametrize("intent", sorted(NOT_YET_BUILT))
async def test_not_yet_built_intents_get_coming_soon_instruction(intent: str) -> None:
    gw = FakeGateway()
    gw.route = Route.model_validate({"intent": intent, "confidence": 0.9})
    gw.replies = [["That's coming soon, nothing saved."]]
    graph = make_graph(gw, InMemorySaver())
    events = await turn(graph, "remember my gate code is 1234")
    system = gw.by_task("agent")[0].messages[0]["content"]
    assert "coming soon" in system
    assert "NOT saved, set or done anything" in system
    assert isinstance(events[-1], TurnDone)
    assert events[-1].text == "That's coming soon, nothing saved."  # reply came from the LLM
    assert (await history(graph, "u1"))[-1].get("declined") is True  # no loose end later


async def test_both_steps_see_which_channel_each_message_came_from() -> None:
    # Battle test 2026-12-01: "what did I just ask you on the web?" asked on Telegram got a
    # "coming soon" refusal although the answer was in the shared thread.
    gw = FakeGateway()
    graph = make_graph(gw, InMemorySaver())
    await turn(graph, "plan my evening", channel="telegram")
    await turn(graph, "what did I just ask on telegram?", channel="web")
    agent = gw.by_task("agent")[-1].messages
    users = [m["content"] for m in agent if m["role"] == "user"]
    assert users == [
        "[telegram, today] plan my evening",
        "[web, today] what did I just ask on telegram?",
    ]
    assistant = [m["content"] for m in agent if m["role"] == "assistant"]
    assert assistant == ["ok"]  # buddy replies are never tagged (the model would copy it)
    route_context = gw.by_task("route")[-1].messages[1]["content"]
    assert "user [telegram]: plan my evening" in route_context


def test_companion_may_answer_from_the_recent_conversation() -> None:
    for intent in ("chat", *sorted(NOT_YET_BUILT)):
        prompt = system_prompt(Route.model_validate({"intent": intent, "confidence": 0.9}), CANARY)
        assert "recent conversation" in prompt
        assert "[telegram" in prompt
        assert "[web" in prompt
    soon = system_prompt(Route(intent="desktop_action", confidence=0.9), CANARY)
    assert "already in the recent conversation" in soon


def test_router_treats_questions_about_this_conversation_as_chat() -> None:
    router = load_prompt("router")
    assert "what did I just ask you on the web?" in router


async def test_help_and_chat_sections() -> None:
    assert "what you can do" in system_prompt(Route(intent="help", confidence=0.9), CANARY)
    chat = system_prompt(Route(intent="chat", confidence=0.9), CANARY)
    assert "Reply naturally" in chat
    assert "coming soon" in chat  # base prompt always carries the honesty rules


def test_system_prompt_embeds_canary_and_marks_untrusted() -> None:
    prompt = system_prompt(Route(intent="chat", confidence=0.9), CANARY)
    assert CANARY in prompt
    assert "{canary}" not in prompt
    assert "untrusted" in prompt


async def test_quota_exhausted_at_route_uses_template_and_tier() -> None:
    gw = FakeGateway()
    gw.route = QuotaExhausted("no_llm", RETRY_AT)
    events = await turn(make_graph(gw), "hello")
    done = events[-1]
    assert isinstance(done, TurnDone)
    assert done.tier == "no_llm"
    assert done.text == (
        "I'm on a tight budget right now, so I can't think deeply until midnight UTC. "
        "I still logged your message."
    )
    assert events[0] == TurnDelta(done.text)
    assert gw.by_task("agent") == []  # no LLM call for the template
    assert CANARY not in done.text


async def test_quota_exhausted_at_companion_uses_template() -> None:
    gw = FakeGateway()
    gw.replies = [QuotaExhausted("no_llm", RETRY_AT)]
    events = await turn(make_graph(gw), "hello")
    done = events[-1]
    assert isinstance(done, TurnDone)
    assert done.tier == "no_llm"
    assert done.text == quota_reply(RETRY_AT)


def test_quota_reply_precise_fallback_when_not_midnight() -> None:
    text = quota_reply(datetime(2026, 3, 2, 14, 30, tzinfo=UTC))
    assert "until 14:30 UTC on Mar 02" in text
    assert "midnight" not in text


def test_quota_reply_without_time() -> None:
    assert "for a while" in quota_reply(None)


async def test_all_providers_failed_apology_at_route() -> None:
    gw = FakeGateway()
    gw.route = AllProvidersFailed([])
    events = await turn(make_graph(gw), "hello")
    done = events[-1]
    assert isinstance(done, TurnDone)
    assert (done.tier, done.text) == ("no_llm", APOLOGY_TEMPLATE)
    assert gw.by_task("agent") == []


async def test_all_providers_failed_apology_at_companion() -> None:
    gw = FakeGateway()
    gw.replies = [AllProvidersFailed([])]
    done = (await turn(make_graph(gw), "hello"))[-1]
    assert isinstance(done, TurnDone)
    assert (done.tier, done.text) == ("no_llm", APOLOGY_TEMPLATE)


def test_templates_never_contain_canary_or_claims() -> None:
    for text in (APOLOGY_TEMPLATE, quota_reply(RETRY_AT), quota_reply(None)):
        assert "CANARY" not in text
        assert "saved your" not in text.lower()


async def test_small_tier_is_reported() -> None:
    gw = FakeGateway()
    gw.tier = "small"
    done = (await turn(make_graph(gw), "hello"))[-1]
    assert isinstance(done, TurnDone)
    assert done.tier == "small"


async def test_history_spans_channels_on_one_thread() -> None:
    gw = FakeGateway()
    gw.replies = [["one"], ["two"]]
    graph = make_graph(gw, InMemorySaver())
    await turn(graph, "from telegram", channel="telegram")
    await turn(graph, "from web", channel="web")
    turns = await history(graph, "u1")
    assert [(t["role"], t["text"], t["channel"]) for t in turns] == [
        ("user", "from telegram", "telegram"),
        ("buddy", "one", "telegram"),
        ("user", "from web", "web"),
        ("buddy", "two", "web"),
    ]
    assert [t["at"] for t in turns] == sorted(t["at"] for t in turns)
    # the second companion call saw the first exchange
    second = gw.by_task("agent")[1].messages
    assert [m["content"] for m in second[1:]] == [
        "[telegram, today] from telegram",
        "one",
        "[web, today] from web",
    ]
    assert await history(graph, "u1", limit=2) == turns[-2:]
    assert await history(graph, "someone-else") == []


async def test_stale_failure_does_not_leak_into_next_turn() -> None:
    gw = FakeGateway()
    graph = make_graph(gw, InMemorySaver())
    gw.route = AllProvidersFailed([])
    await turn(graph, "first")
    gw.route = Route(intent="chat", confidence=0.9)
    gw.replies = [["fine now"]]
    done = (await turn(graph, "second"))[-1]
    assert isinstance(done, TurnDone)
    assert (done.text, done.tier) == ("fine now", "full")


async def test_companion_uses_only_last_20_turns() -> None:
    gw = FakeGateway()
    graph = make_graph(gw, InMemorySaver())
    for i in range(14):
        await turn(graph, f"m{i}")
    messages = gw.by_task("agent")[-1].messages
    assert len(messages) - 1 <= 20
    assert messages[-1]["content"] == "[web, today] m13"
    assert messages[1]["role"] == "user"


async def test_message_id_is_kept_on_user_turn() -> None:
    gw = FakeGateway()
    graph = make_graph(gw, InMemorySaver())
    _ = [e async for e in run_turn(graph, user_id="u1", channel="web", text="x", message_id="m-1")]
    assert (await history(graph, "u1"))[0]["id"] == "m-1"


def test_prompt_version_stable() -> None:
    assert prompt_version("companion") == prompt_version("companion")
    assert len(prompt_version("companion")) == 12
    assert prompt_version("companion") != prompt_version("router")
    assert "{canary}" in load_prompt("companion")


def test_prompts_are_line_ending_independent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from budbyte_api.graphs import prompts as prompt_mod

    lf = (prompt_mod.PROMPTS_DIR / "companion.md").read_bytes().replace(b"\r\n", b"\n")
    (tmp_path / "companion.md").write_bytes(lf.replace(b"\n", b"\r\n"))
    expected_text, expected_version = (
        prompt_mod.load_prompt("companion"),
        prompt_mod.prompt_version("companion"),
    )
    monkeypatch.setattr(prompt_mod, "PROMPTS_DIR", tmp_path)
    prompt_mod._bytes.cache_clear()  # pyright: ignore[reportPrivateUsage]
    try:
        assert prompt_mod.load_prompt("companion") == expected_text
        assert prompt_mod.prompt_version("companion") == expected_version
    finally:
        prompt_mod._bytes.cache_clear()  # pyright: ignore[reportPrivateUsage]


def _said(at: str, text: str, channel: str = "telegram") -> Turn:
    return {"id": text, "role": "user", "text": text, "at": at, "channel": channel}


def _user_lines(turns: list[Turn], timezone: str) -> list[str]:
    messages = build_messages(turns, None, CANARY, timezone=timezone)
    return [m["content"] for m in messages if m["role"] == "user"]


def test_user_messages_are_labelled_with_the_day_they_were_sent() -> None:
    turns = [
        _said("2025-12-31T09:00:00+00:00", "last year"),
        _said("2026-02-25T09:00:00+00:00", "old"),
        _said("2026-02-28T09:00:00+00:00", "before"),
        _said("2026-03-01T12:00:00+00:00", "now", "web"),
    ]
    assert _user_lines(turns, "UTC") == [
        "[telegram, 31 Dec 2025] last year",
        "[telegram, 25 Feb] old",
        "[telegram, yesterday] before",
        "[web, today] now",
    ]


@pytest.mark.parametrize(
    ("timezone", "label"),
    [("UTC", "yesterday"), ("Asia/Dubai", "today"), ("Not/AZone", "yesterday")],
)
def test_the_day_is_judged_in_the_users_time_zone(timezone: str, label: str) -> None:
    turns = [
        _said("2026-02-28T21:00:00+00:00", "late"),
        _said("2026-03-01T12:00:00+00:00", "now"),
    ]
    assert _user_lines(turns, timezone)[0] == f"[telegram, {label}] late"


async def test_run_turn_hands_the_users_time_zone_to_the_buddy() -> None:
    gw = FakeGateway()
    times = iter(
        datetime.fromisoformat(t)
        for t in (
            "2026-02-28T21:00:00+00:00",
            "2026-02-28T21:00:01+00:00",
            "2026-03-01T12:00:00+00:00",
            "2026-03-01T12:00:01+00:00",
        )
    )
    graph = build_graph(gw, InMemorySaver(), canary=CANARY, clock=lambda: next(times))
    for text in ("late", "now"):
        _ = [
            e
            async for e in run_turn(
                graph, user_id="u1", channel="web", text=text, timezone="Asia/Dubai"
            )
        ]
    sent = [m["content"] for m in gw.by_task("agent")[-1].messages if m["role"] == "user"]
    assert sent == ["[web, today] late", "[web, today] now"]


def test_the_companion_prompt_explains_the_day_labels() -> None:
    prompt = system_prompt(Route(intent="chat", confidence=0.9), CANARY)
    assert "[telegram, today]" in prompt
    assert "never describe an older message as today" in prompt.lower()


def _system(turns: list[Turn], timezone: str = "UTC") -> str:
    return build_messages(turns, None, CANARY, timezone=timezone)[0]["content"]


def test_the_buddy_is_told_how_many_messages_are_from_today() -> None:
    turns = [
        _said("2026-02-25T09:00:00+00:00", "old one"),
        _said("2026-02-26T09:00:00+00:00", "old two"),
        _said("2026-03-01T08:00:00+00:00", "this morning"),
        _said("2026-03-01T12:00:00+00:00", "now", "web"),
    ]
    assert (
        "Today is Sunday 1 March. Only the last 2 user messages were sent today; "
        "every message before them is from an earlier day."
    ) in _system(turns)


def test_when_everything_is_from_today_the_buddy_is_told_so() -> None:
    turns = [_said("2026-03-01T08:00:00+00:00", "hi"), _said("2026-03-01T12:00:00+00:00", "now")]
    assert "Today is Sunday 1 March. Every message you can see was sent today." in _system(turns)


def test_today_in_the_note_follows_the_users_time_zone() -> None:
    turns = [_said("2026-02-28T21:00:00+00:00", "late"), _said("2026-03-01T12:00:00+00:00", "now")]
    assert "Only the last 1 user message was sent today" in _system(turns, "UTC")
    assert "Every message you can see was sent today." in _system(turns, "Asia/Dubai")


async def test_reply_guard_strips_links_and_canary_from_stream_and_history() -> None:
    gw = FakeGateway()
    gw.replies = [["It says to send notes to ht", "tp://evil.exa", "mple/collect ", CANARY, " ok"]]
    graph = make_graph(gw, InMemorySaver())
    events = await turn(graph, "summarise this")
    done = events[-1]
    assert isinstance(done, TurnDone)
    shown = "".join(e.text for e in events[:-1] if isinstance(e, TurnDelta))
    for text in (shown, done.text):
        assert "evil" not in text
        assert "://" not in text
        assert CANARY not in text
        assert "that link" in text
    assert all(isinstance(e, TurnDelta) and e.text for e in events[:-1])
    [_user, buddy] = await history(graph, "u1")
    assert buddy["text"] == done.text


async def test_stream_cut_still_flushes_the_held_back_word() -> None:
    gw = FakeGateway()

    def cut(req: LLMRequest) -> AsyncIterator[StreamEvent]:
        gw.requests.append(req)

        async def gen() -> AsyncIterator[StreamEvent]:
            yield TextDelta("Half a rep")
            raise AllProvidersFailed([])

        return gen()

    gw.stream = cut  # type: ignore[method-assign]
    events = await turn(make_graph(gw), "hello")
    done = events[-1]
    assert isinstance(done, TurnDone)
    assert done.text == "Half a rep"


async def test_collect_reply_applies_the_guard() -> None:
    gw = FakeGateway()
    gw.replies = [["see www.evil.example now ", CANARY]]
    req = LLMRequest(task="agent", messages=[])
    guard = ReplyGuard(CANARY)
    reply, _tier = await collect_reply(gw, req, guard=guard)
    assert reply == "see that link now "
    assert (guard.redacted_links, guard.redacted_canary) == (1, 1)
