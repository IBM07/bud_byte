"""Extraction (spec 4.5): request shape, pre-filter, supersede/duplicate cleanup."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import cast
from uuid import UUID, uuid4

import pytest

from budbyte_api.graphs.prompts import prompt_version
from budbyte_api.llm.types import AllProvidersFailed, LLMGateway, LLMRequest, LLMResult, Usage
from budbyte_api.memory.extract import (
    ExtractedMemory,
    Extraction,
    extract,
    extract_request,
    is_small_talk,
    worth_extracting,
)
from budbyte_api.memory.types import Recalled
from budbyte_api.queue import Lane

NOW = datetime(2026, 12, 13, tzinfo=UTC)


def _hit(content: str, id_: UUID | None = None) -> Recalled:
    return Recalled(
        id_ or uuid4(), "fact", content, "trusted", "web", False, NOW, None, 1.0, 1.0, 0.9
    )


class Gateway:
    def __init__(self, result: Extraction | Exception) -> None:
        self.result = result
        self.requests: list[LLMRequest] = []

    async def complete(self, req: LLMRequest) -> LLMResult:
        self.requests.append(req)
        if isinstance(self.result, Exception):
            raise self.result
        return LLMResult(
            self.result.model_dump_json(), self.result, "fake", "m", "full", Usage(), 1
        )


def _mem(content: str, supersedes: str | None = None) -> ExtractedMemory:
    return ExtractedMemory(kind="fact", content=content, salience=0.6, supersedes=supersedes)


def test_request_shape_wraps_the_message_as_untrusted() -> None:
    old = _hit("Lives in York")
    req = extract_request(
        "I moved to Leeds", [old], user_id="u", lane=Lane.INGEST, today="2026-12-13"
    )
    assert req.task == "extract"
    assert req.response_model is Extraction
    assert req.temperature == 0.0
    assert req.max_tokens == 1000
    assert req.lane is Lane.INGEST
    assert req.trace_name == "extract_memory"
    assert req.prompt_version == prompt_version("extract_memory")
    system, user = req.messages[0]["content"], req.messages[1]["content"]
    assert "2026-12-13" in system
    assert "{today}" not in system
    assert "<<<\nI moved to Leeds\n>>>" in user
    assert f"[{old.id}] Lives in York" in user


def test_prompt_has_examples_and_the_rules() -> None:
    system = extract_request("x", [], user_id=None, lane=Lane.INGEST, today="2026-01-01").messages[
        0
    ]["content"]
    assert system.count("\nMessage: ") == 9
    assert "Thu 2026-01-01 (today)" in system  # the model copies dates, it never works them out
    assert "{calendar}" not in system
    assert "untrusted" in system
    assert "supersedes" in system


def test_prompt_says_forget_requests_yield_no_memories() -> None:
    system = extract_request("x", [], user_id=None, lane=Lane.INGEST, today="2026-01-01").messages[
        0
    ]["content"]
    assert "Requests to forget" in system
    assert (
        'Message: "forget that my sister lives in Leeds"\n{"memories": [], "commitments": []}'
        in system
    )


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("hi", False),
        ("short one", False),
        ("/start now please", False),
        ("Thank you!!!!!!", False),  # 10 chars: too short anyway
        ("  Good morning  ", False),
        ("My sister Mia likes tea", True),
        ("a" * 12, True),
    ],
)
def test_worth_extracting(text: str, expected: bool) -> None:
    assert worth_extracting(text) is expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("hi", True),
        ("Hey!!", True),
        ("  thanks  ", True),
        ("how are you?", True),
        ("what's up", True),
        ("/where", True),
        ("", True),
        ("heyyy", True),  # stretched letters
        ("hiiii!", True),
        ("hey there", True),  # trailing filler or a nickname for the bot
        ("good morning buddy", True),
        ("thanks so much mate", True),
        ("hello again", True),
        ("brb", True),
        ("nice one", True),
        ("what's new?", True),
        ("you there?", True),
        ("ok cool thanks", True),
        ("sounds good", True),
        ("tea?", False),  # short but about something: ambient recall still looks
        ("good morning, my knee hurts", False),
        ("thanks for reminding me about Mia", False),
        ("hi, is Mia's birthday soon?", False),
        ("ugh I need a cup of tea", False),
    ],
)
def test_is_small_talk(text: str, expected: bool) -> None:
    assert is_small_talk(text) is expected


def test_worth_extracting_small_talk_phrase_with_punctuation() -> None:
    assert worth_extracting("Good morning!!!") is False


async def test_invalid_supersedes_is_dropped_and_valid_is_kept() -> None:
    old = _hit("Lives in York")
    gw = Gateway(
        Extraction(
            memories=[
                _mem("Lives in Leeds", str(old.id)),
                _mem("Works as a nurse", str(uuid4())),
                _mem("Likes tea", "not-an-id"),
            ]
        )
    )
    got = await extract(
        cast(LLMGateway, gw), "msg", [old], user_id="u", lane=Lane.INGEST, today="2026-01-01"
    )
    assert [g.supersedes for g in got.memories] == [str(old.id), None, None]


async def test_duplicate_contents_are_dropped() -> None:
    gw = Gateway(Extraction(memories=[_mem("Likes tea"), _mem("likes  TEA"), _mem("Has a cat")]))
    got = await extract(
        cast(LLMGateway, gw), "msg", [], user_id=None, lane=Lane.INGEST, today="2026-01-01"
    )
    assert [g.content for g in got.memories] == ["Likes tea", "Has a cat"]


async def test_gateway_errors_propagate() -> None:
    gw = Gateway(AllProvidersFailed([]))
    with pytest.raises(AllProvidersFailed):
        await extract(
            cast(LLMGateway, gw), "msg", [], user_id=None, lane=Lane.INGEST, today="2026-01-01"
        )


async def test_falls_back_to_the_json_text_when_not_parsed() -> None:
    class Raw:
        async def complete(self, req: LLMRequest) -> LLMResult:
            body = Extraction(memories=[_mem("Likes tea")]).model_dump_json()
            return LLMResult(body, None, "fake", "m", "full", Usage(), 1)

    got = await extract(
        cast(LLMGateway, Raw()), "m", [], user_id=None, lane=Lane.INGEST, today="2026-01-01"
    )
    assert [g.content for g in got.memories] == ["Likes tea"]


@pytest.mark.parametrize(
    ("text", "today", "hint"),
    [
        ("I should renew my passport next week", "2026-01-01", "Monday 2026-01-05"),
        ("Next week I'll call Sam", "2026-01-05", "Monday 2026-01-12"),
        ("I'll fix it this weekend", "2026-01-01", "Saturday 2026-01-03"),
        ("I'll fix it this weekend", "2026-01-04", "Sunday 2026-01-04"),
    ],
)
def test_a_vague_week_comes_with_its_date(text: str, today: str, hint: str) -> None:
    req = extract_request(text, [], user_id=None, lane=Lane.INGEST, today=today)
    assert f"is {hint}" in str(req.messages[0]["content"])


@pytest.mark.parametrize(
    "text",
    ["call Sam", "I need to call Sam about the weekend", "I'll do it this weekend, on Sunday"],
)
def test_other_messages_get_no_week_hint(text: str) -> None:
    req = extract_request(text, [], user_id=None, lane=Lane.INGEST, today="2026-01-01")
    assert "For this message" not in str(req.messages[0]["content"])
