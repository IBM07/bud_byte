"""Pure-Python memory units: strength, content normalisation, cursors, embed fallback."""

from __future__ import annotations

import math
from datetime import UTC, datetime, timedelta
from typing import cast
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi import FastAPI

from budbyte_api.llm.types import EmbeddingUnavailable, LLMGateway, QuotaExhausted
from budbyte_api.memory.service import MemoryService
from budbyte_api.memory.store import (
    InvalidMemory,
    decode_cursor,
    encode_cursor,
    normalise,
    require_content,
)
from budbyte_api.memory.strength import FLOOR, half_life_days, strength
from budbyte_api.queue import Lane

NOW = datetime(2026, 12, 13, 12, 0, tzinfo=UTC)


def _s(
    *,
    salience: float = 0.5,
    recalls: int = 0,
    age_days: float = 0.0,
    pinned: bool = False,
    recalled_age_days: float | None = None,
) -> float:
    created = NOW - timedelta(days=age_days)
    recalled = None if recalled_age_days is None else NOW - timedelta(days=recalled_age_days)
    return strength(salience, recalls, created, recalled, pinned, NOW)


def test_pinned_is_always_one() -> None:
    assert _s(pinned=True, age_days=10_000) == 1.0


def test_fresh_memory_is_one() -> None:
    assert _s() == pytest.approx(1.0)


def test_exactly_one_half_life_is_half() -> None:
    hl = half_life_days(0.5, 0)
    assert hl == 14.0
    assert _s(age_days=hl) == pytest.approx(0.5)


def test_floor() -> None:
    assert _s(age_days=100_000) == FLOOR == 0.05


def test_more_recalls_decay_slower() -> None:
    assert _s(recalls=3, age_days=30) > _s(recalls=0, age_days=30)


def test_age_runs_from_last_recall() -> None:
    assert _s(age_days=100, recalled_age_days=1) > _s(age_days=100)


def test_future_timestamps_never_exceed_one() -> None:
    assert _s(age_days=-5) == 1.0


def test_half_life_formula() -> None:
    assert half_life_days(1.0, 2) == pytest.approx(14 * 3 * 1.5)
    assert math.isclose(_s(salience=1.0, recalls=2, age_days=63.0), 0.5)


def test_normalise_collapses_whitespace_truncates_and_hashes() -> None:
    content, digest = normalise("  I  like\n tea \t")
    assert content == "I like tea"
    assert normalise("i LIKE tea")[1] == digest
    assert len(normalise("x" * 900)[0]) == 500
    assert len(digest) == 64


def test_cursor_round_trip() -> None:
    mid = uuid4()
    cursor = encode_cursor(NOW, mid)
    assert decode_cursor(cursor) == (NOW, mid)


@pytest.mark.parametrize("bad", ["", "not-base64!!", "bnVsbA==", "W10="])
def test_bad_cursor_raises_value_error(bad: str) -> None:
    with pytest.raises(ValueError, match="cursor"):
        decode_cursor(bad)


class _FailingGateway:
    def __init__(self, exc: Exception) -> None:
        self.exc = exc
        self.calls = 0

    async def embed(self, texts: list[str], *, user_id: str | None, lane: Lane) -> object:
        self.calls += 1
        raise self.exc


def _service(gateway: object, *, ready: bool = True) -> MemoryService:
    return MemoryService(
        cast(object, None),  # pyright: ignore[reportArgumentType]
        cast(LLMGateway, gateway),
        ready,
        cast(object, None),  # pyright: ignore[reportArgumentType]
        cast(object, None),  # pyright: ignore[reportArgumentType]
        lambda: NOW,
    )


@pytest.mark.parametrize("exc", [EmbeddingUnavailable("down"), QuotaExhausted("no_llm")])
async def test_embed_failures_become_none(exc: Exception) -> None:
    uid: UUID = uuid4()
    gw = _FailingGateway(exc)
    assert await _service(gw).embed_texts(uid, ["hi"], Lane.INTERACTIVE) is None
    assert gw.calls == 1


async def test_embed_skipped_when_embedder_not_ready() -> None:
    gw = _FailingGateway(EmbeddingUnavailable("x"))
    assert await _service(gw, ready=False).embed_texts(uuid4(), ["hi"], Lane.INTERACTIVE) is None
    assert gw.calls == 0


async def test_without_a_database_the_app_has_no_memory_service(
    client: httpx.AsyncClient,
) -> None:
    app = cast(FastAPI, cast(httpx.ASGITransport, client._transport).app)  # pyright: ignore[reportPrivateUsage]
    assert app.state.memory is None
    assert app.state.chat.memory is None


def test_thirty_year_old_zero_salience_memory_hits_the_floor_without_raising() -> None:
    assert _s(salience=0.0, age_days=30 * 365) == FLOOR


def test_empty_content_is_invalid() -> None:
    with pytest.raises(InvalidMemory):
        require_content(" \n\t ")
    assert issubclass(InvalidMemory, ValueError)
