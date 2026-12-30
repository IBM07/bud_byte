"""Pure-Python memory units: strength, content normalisation, cursors, embed fallback."""

from __future__ import annotations

import math
from datetime import UTC, datetime, timedelta
from typing import Any, cast
from uuid import UUID, uuid4

import httpx
import pytest
import structlog
from fastapi import FastAPI

from budbyte_api.llm.types import (
    EmbeddingUnavailable,
    LLMGateway,
    QuotaExhausted,
    RerankUnavailable,
)
from budbyte_api.memory.config import AMBIENT_CANDIDATES, AMBIENT_K
from budbyte_api.memory.service import MemoryService
from budbyte_api.memory.store import (
    InvalidMemory,
    decode_cursor,
    encode_cursor,
    normalise,
    require_content,
)
from budbyte_api.memory.strength import FLOOR, half_life_days, strength
from budbyte_api.memory.types import Recalled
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


async def test_embed_calls_carry_the_user_id_for_the_per_user_cap() -> None:
    seen: list[str | None] = []

    class Recording:
        async def embed(self, texts: list[str], *, user_id: str | None, lane: Lane) -> object:
            seen.append(user_id)
            raise EmbeddingUnavailable("stop here")

    uid = uuid4()
    svc = _service(Recording())
    assert await svc.embed_texts(uid, ["hi"], Lane.INTERACTIVE) is None
    assert seen == [str(uid)]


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


class _Tx:
    async def __aenter__(self) -> _Tx:
        return self

    async def __aexit__(self, *_a: object) -> None:
        return None

    def begin(self) -> _Tx:
        return self


@pytest.mark.parametrize("shown", [True, False])
async def test_supersedes_survives_only_when_search_showed_the_old_memory(
    monkeypatch: pytest.MonkeyPatch, shown: bool
) -> None:
    from budbyte_api.llm.types import LLMRequest, LLMResult, Usage
    from budbyte_api.memory import service as svc_mod
    from budbyte_api.memory.extract import ExtractedMemory, Extraction
    from budbyte_api.memory.types import NewMemory, Recalled, StoreOutcome
    from budbyte_api.redis_keys import RedisKeys

    old_id = uuid4()
    hit = Recalled(
        old_id, "place", "Lives in Delhi", "trusted", "web", False, NOW, None, 1.0, 1, 0.9
    )
    stored: list[NewMemory] = []

    async def fake_search(*_a: object, **_k: object) -> list[Recalled]:
        return [hit] if shown else []

    async def fake_store(
        _db: object, *, items: list[NewMemory], **_k: object
    ) -> list[StoreOutcome]:
        stored.extend(items)
        return [StoreOutcome(uuid4(), "inserted") for _ in items]

    class Gw:
        async def complete(self, req: LLMRequest) -> LLMResult:
            item = Extraction(
                memories=[
                    ExtractedMemory(
                        kind="place",
                        content="Lives in Mumbai",
                        salience=0.9,
                        supersedes=str(old_id),
                    )
                ]
            )
            return LLMResult(item.model_dump_json(), item, "f", "m", "full", Usage(), 1)

    monkeypatch.setattr(svc_mod, "search", fake_search)
    monkeypatch.setattr(svc_mod.memory_store, "store", fake_store)
    svc = MemoryService(
        cast(Any, lambda: _Tx()),
        cast(LLMGateway, Gw()),
        False,  # embeddings off: keyword-only search
        cast(Any, None),
        RedisKeys("t:"),
        lambda: NOW,
    )
    await svc.extract_and_store(
        uuid4(), "Lives in Mumbai now", channel="web", message_id="m", trust="trusted",
        lane=Lane.INGEST,
    )  # fmt: skip
    [item] = stored
    assert item.supersedes == (old_id if shown else None)


@pytest.mark.parametrize(
    ("zone", "today"),
    [
        (None, "2026-12-13"),  # default UTC: 12:00Z
        ("UTC", "2026-12-13"),
        ("Pacific/Auckland", "2026-12-14"),  # 01:00 the next morning there
        ("America/Los_Angeles", "2026-12-13"),
        ("Not/AZone", "2026-12-13"),  # unknown names fall back to UTC instead of failing
    ],
)
async def test_extraction_today_is_the_users_local_date(
    monkeypatch: pytest.MonkeyPatch, zone: str | None, today: str
) -> None:
    from budbyte_api.llm.types import LLMRequest, LLMResult, Usage
    from budbyte_api.memory import service as svc_mod
    from budbyte_api.memory.extract import Extraction
    from budbyte_api.redis_keys import RedisKeys

    seen: list[str] = []

    async def fake_search(*_a: object, **_k: object) -> list[object]:
        return []

    class Gw:
        async def complete(self, req: LLMRequest) -> LLMResult:
            seen.append(str(req.messages[0]["content"]))
            item = Extraction(memories=[])
            return LLMResult(item.model_dump_json(), item, "f", "m", "full", Usage(), 1)

    monkeypatch.setattr(svc_mod, "search", fake_search)
    svc = MemoryService(
        cast(Any, lambda: _Tx()),
        cast(LLMGateway, Gw()),
        False,
        cast(Any, None),
        RedisKeys("t:"),
        lambda: NOW,
    )
    kw: dict[str, Any] = {} if zone is None else {"timezone": zone}
    await svc.extract_and_store(
        uuid4(), "Lives in Mumbai now", channel="web", message_id="m", trust="trusted",
        lane=Lane.INGEST, **kw,
    )  # fmt: skip
    assert f"Today is {today}." in seen[0]


# --- trust: untrusted memories fade faster, and trust is never laundered by dedupe -----------


def test_untrusted_half_life_is_halved() -> None:
    assert half_life_days(0.5, 0, "untrusted") == pytest.approx(7.0)
    assert half_life_days(0.5, 0, "trusted") == 14.0
    assert half_life_days(0.5, 0) == 14.0


def test_untrusted_strength_fades_faster_than_trusted() -> None:
    created = NOW - timedelta(days=7)
    untrusted = strength(0.5, 0, created, None, False, NOW, "untrusted")
    assert untrusted == pytest.approx(0.5)  # one (halved) half-life
    assert strength(0.5, 0, created, None, False, NOW, "trusted") > untrusted


def test_pinned_untrusted_is_still_one() -> None:
    assert strength(0.5, 0, NOW - timedelta(days=900), None, True, NOW, "untrusted") == 1.0


def test_strength_sql_halves_the_untrusted_half_life() -> None:
    from budbyte_api.memory.strength import STRENGTH_SQL

    assert "m.trust = 'untrusted'" in STRENGTH_SQL


@pytest.mark.parametrize(
    ("item", "nearest", "expected"),
    [
        ("trusted", "untrusted", "supersede"),  # the user's own words replace the unverified row
        ("trusted", "trusted", "reinforce"),
        ("untrusted", "untrusted", "reinforce"),
        ("untrusted", "trusted", "skip"),  # untrusted text never touches a trusted row
    ],
)
def test_vector_dedupe_decision(item: str, nearest: str, expected: str) -> None:
    from budbyte_api.memory.store import vector_dedupe_decision

    assert vector_dedupe_decision(item, nearest) == expected  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("new", "old", "expected"),
    [
        ("Work locker is 5678", "Gym locker is 1234", True),  # a different number
        ("Dentist is on Friday", "The dentist is on Tuesday", True),
        ("dentist is on friday", "dentist is on tuesday", True),  # as typed on a phone
        ("Is meeting Priya at noon", "Is meeting Sam at noon", True),
        ("Priya likes tea", "Sam likes tea", True),
        ("Rent is $1,250", "Rent is $1,200", True),
        ("Prefers black coffee", "Likes their coffee black", False),  # only reworded
        ("Meets Sam", "Meets Sam on Friday 14 March", False),  # nothing new in it
        ("Lives in PUNE", "Lives in Pune", False),
    ],
)
def test_new_details_are_never_merged_away(new: str, old: str, expected: bool) -> None:
    from budbyte_api.memory.store import adds_details

    assert adds_details(new, old) is expected


@pytest.mark.parametrize(
    ("item", "existing", "expected"),
    [
        ("trusted", "untrusted", "reinforce"),  # byte-identical text: safe to upgrade
        ("trusted", "trusted", "reinforce"),
        ("untrusted", "untrusted", "reinforce"),
        ("untrusted", "trusted", "skip"),
    ],
)
def test_hash_dedupe_decision(item: str, existing: str, expected: str) -> None:
    from budbyte_api.memory.store import hash_dedupe_decision

    assert hash_dedupe_decision(item, existing) == expected  # type: ignore[arg-type]


def _new(trust: str) -> Any:
    from budbyte_api.memory.types import NewMemory

    return NewMemory("fact", "x", 0.5, trust, "web")  # type: ignore[arg-type]


def test_vector_reinforce_never_changes_trust_but_hash_reinforce_may_upgrade() -> None:
    from budbyte_api.memory.store import reinforce_values

    assert "trust" not in reinforce_values(_new("trusted"), None, None, NOW, upgrade_trust=False)
    assert reinforce_values(_new("trusted"), None, None, NOW, upgrade_trust=True)["trust"] == (
        "trusted"
    )
    assert "trust" not in reinforce_values(_new("untrusted"), None, None, NOW, upgrade_trust=True)


# --- round 2: extractor trust filter, upsert guard, savepoint insert -------------------------


def _upsert_sql(trust: str) -> str:
    from sqlalchemy.dialects import postgresql

    from budbyte_api.memory.store import upsert_statement

    item = _new(trust)
    row = {"user_id": uuid4(), "content_hash": "h", "content": "x", "kind": "fact"}
    stmt = upsert_statement(row, item, None, None, NOW)
    return str(stmt.compile(dialect=postgresql.dialect()))


def test_upsert_never_lets_an_untrusted_item_update_a_trusted_row() -> None:
    untrusted = _upsert_sql("untrusted")
    assert "WHERE memories.trust = %(trust_1)s" in untrusted
    assert "WHERE memories.trust" not in _upsert_sql("trusted")


class _Nested:
    async def __aenter__(self) -> _Nested:
        return self

    async def __aexit__(self, *_a: object) -> None:
        return None


class _RacingDb:
    def __init__(self, exc: Exception) -> None:
        self.exc = exc
        self.savepoints = 0

    def begin_nested(self) -> _Nested:
        self.savepoints += 1
        return _Nested()

    async def execute(self, *_a: object, **_k: object) -> object:
        raise self.exc


async def test_a_lost_hash_race_inside_a_savepoint_returns_none() -> None:
    from sqlalchemy.exc import IntegrityError

    from budbyte_api.memory.store import _insert_row  # pyright: ignore[reportPrivateUsage]

    exc = IntegrityError(
        "insert", {}, Exception('duplicate key value violates "uq_memories_user_hash"')
    )
    db = _RacingDb(exc)
    assert await _insert_row(cast(Any, db), {"content": "x"}) is None
    assert db.savepoints == 1


async def test_other_integrity_errors_still_fail() -> None:
    from sqlalchemy.exc import IntegrityError

    from budbyte_api.memory.store import _insert_row  # pyright: ignore[reportPrivateUsage]

    exc = IntegrityError("insert", {}, Exception("violates foreign key constraint"))
    with pytest.raises(IntegrityError):
        await _insert_row(cast(Any, _RacingDb(exc)), {"content": "x"})


@pytest.mark.parametrize(
    ("turn_trust", "shown_ids", "expect_supersedes"),
    [("trusted", "trusted-only", False), ("untrusted", "all", True)],
)
async def test_extractor_only_sees_rows_the_turn_may_supersede(
    monkeypatch: pytest.MonkeyPatch, turn_trust: str, shown_ids: str, expect_supersedes: bool
) -> None:
    from budbyte_api.llm.types import LLMRequest, LLMResult, Usage
    from budbyte_api.memory import service as svc_mod
    from budbyte_api.memory.extract import ExtractedMemory, Extraction
    from budbyte_api.memory.types import NewMemory, Recalled, StoreOutcome
    from budbyte_api.redis_keys import RedisKeys

    untrusted_id, trusted_id = uuid4(), uuid4()

    def hit(mid: UUID, content: str, trust: str) -> Recalled:
        return Recalled(mid, "place", content, trust, "web", False, NOW, None, 1.0, 1, 0.9)

    candidates = [
        hit(untrusted_id, "Lives in Delhi", "untrusted"),
        hit(trusted_id, "Works in Pune", "trusted"),
    ]
    asked: list[int] = []

    async def fake_search(*_a: object, k: int, **_k: object) -> list[Recalled]:
        asked.append(k)
        return candidates

    stored: list[NewMemory] = []

    async def fake_store(
        _db: object, *, items: list[NewMemory], **_k: object
    ) -> list[StoreOutcome]:
        stored.extend(items)
        return [StoreOutcome(uuid4(), "inserted") for _ in items]

    seen: list[str] = []

    class Gw:
        async def complete(self, req: LLMRequest) -> LLMResult:
            seen.append(str(req.messages[-1]["content"]))
            item = Extraction(
                memories=[
                    ExtractedMemory(
                        kind="place", content="Lives in Mumbai", salience=0.9,
                        supersedes=str(untrusted_id),
                    )
                ]
            )  # fmt: skip
            return LLMResult(item.model_dump_json(), item, "f", "m", "full", Usage(), 1)

    monkeypatch.setattr(svc_mod, "search", fake_search)
    monkeypatch.setattr(svc_mod.memory_store, "store", fake_store)
    svc = MemoryService(
        cast(Any, lambda: _Tx()), cast(LLMGateway, Gw()), False, cast(Any, None),
        RedisKeys("t:"), lambda: NOW,
    )  # fmt: skip
    await svc.extract_and_store(
        uuid4(), "Lives in Mumbai now", channel="web", message_id="m", trust=turn_trust,  # type: ignore[arg-type]
        lane=Lane.INGEST,
    )  # fmt: skip
    assert (str(untrusted_id) in seen[0]) is (shown_ids == "all")
    assert (str(trusted_id) in seen[0]) is True
    [item] = stored
    assert (item.supersedes == untrusted_id) is expect_supersedes
    if turn_trust == "trusted":
        assert asked[0] > 3  # fetched extra candidates so up to 3 trusted rows can still show


def test_light_reads_exclude_the_vector_column_but_report_whether_it_exists() -> None:
    from sqlalchemy.dialects import postgresql

    from budbyte_api.memory.store import _light_select  # pyright: ignore[reportPrivateUsage]

    sql = str(_light_select().compile(dialect=postgresql.dialect()))
    columns = sql.split(" FROM ")[0]
    assert "memories.embedding IS NOT NULL" in columns
    assert "memories.embedding," not in columns
    assert not columns.rstrip().endswith("memories.embedding")


# --- ambient recall (ADR 0008) --------------------------------------------------------------


def _hit(content: str) -> Recalled:
    return Recalled(
        id=uuid4(),
        kind="preference",
        content=content,
        trust="trusted",
        source_channel="web",
        pinned=False,
        created_at=NOW,
        last_recalled_at=None,
        strength=1.0,
        score=0.1,
        cos=0.6,
    )


class _RerankGateway:
    def __init__(self, scores: list[float] | None = None, exc: Exception | None = None) -> None:
        self.scores = scores or []
        self.exc = exc
        self.calls: list[tuple[str, list[str], str | None]] = []

    async def rerank(self, query: str, texts: list[str], *, user_id: str | None) -> list[float]:
        self.calls.append((query, texts, user_id))
        if self.exc is not None:
            raise self.exc
        return self.scores[: len(texts)]


class _AmbientService(MemoryService):
    """Candidate search and touch stubbed out: these need Postgres (integration tests)."""

    def __init__(self, gateway: object, hits: list[Recalled]) -> None:
        super().__init__(
            cast(object, None),  # pyright: ignore[reportArgumentType]
            cast(LLMGateway, gateway),
            True,
            cast(object, None),  # pyright: ignore[reportArgumentType]
            cast(object, None),  # pyright: ignore[reportArgumentType]
            lambda: NOW,
        )
        self.hits = hits
        self.recall_calls: list[dict[str, object]] = []
        self.touched: list[list[UUID]] = []
        self.gone: set[UUID] = set()

    async def recall(  # type: ignore[override]
        self, user_id: UUID, query: str, **kw: object
    ) -> list[Recalled]:
        self.recall_calls.append(kw)
        return self.hits

    async def touch(self, user_id: UUID, ids: list[UUID]) -> set[UUID]:
        self.touched.append(ids)
        return set(ids) - self.gone


async def test_ambient_skips_small_talk_without_any_call() -> None:
    gw = _RerankGateway([0.9])
    svc = _AmbientService(gw, [_hit("Likes jasmine tea")])
    assert await svc.ambient(uuid4(), "hi!") == []
    assert svc.recall_calls == []
    assert gw.calls == []


async def test_ambient_keeps_only_relevant_hits_best_first_and_touches_them() -> None:
    tea, mia, gym = _hit("Likes jasmine tea"), _hit("Sister is Mia"), _hit("Gym on Mondays")
    gw = _RerankGateway([0.2, 0.0001, 0.6])
    svc = _AmbientService(gw, [tea, mia, gym])
    uid = uuid4()
    kept = await svc.ambient(uid, "ugh I need tea before the gym")
    assert kept == [gym, tea]
    assert svc.recall_calls == [{"k": AMBIENT_CANDIDATES, "touch": False}]
    assert gw.calls == [
        ("ugh I need tea before the gym", [tea.content, mia.content, gym.content], str(uid))
    ]
    assert svc.touched == [[gym.id, tea.id]]


async def test_a_memory_forgotten_while_it_was_ranked_is_left_out() -> None:
    tea, gym = _hit("Likes jasmine tea"), _hit("Gym on Mondays")
    svc = _AmbientService(_RerankGateway([0.2, 0.6]), [tea, gym])
    svc.gone = {gym.id}
    assert await svc.ambient(uuid4(), "ugh I need tea before the gym") == [tea]


async def test_ambient_caps_at_ambient_k() -> None:
    hits = [_hit(f"memory {i}") for i in range(AMBIENT_K + 2)]
    svc = _AmbientService(_RerankGateway([0.9] * len(hits)), hits)
    assert len(await svc.ambient(uuid4(), "tell me about memory things")) == AMBIENT_K


async def test_ambient_with_nothing_relevant_touches_nothing() -> None:
    svc = _AmbientService(_RerankGateway([0.0001]), [_hit("Likes jasmine tea")])
    assert await svc.ambient(uuid4(), "can you help me plan my week?") == []
    assert svc.touched == []


async def test_ambient_with_no_candidates_skips_the_reranker() -> None:
    gw = _RerankGateway()
    assert await _AmbientService(gw, []).ambient(uuid4(), "plan my week") == []
    assert gw.calls == []


@pytest.mark.parametrize("exc", [RerankUnavailable("down"), QuotaExhausted("no_llm")])
async def test_ambient_fails_safe_to_nothing(exc: Exception) -> None:
    svc = _AmbientService(_RerankGateway(exc=exc), [_hit("Likes jasmine tea")])
    with structlog.testing.capture_logs() as logs:
        assert await svc.ambient(uuid4(), "I need tea") == []
    assert svc.touched == []
    skipped = [e for e in logs if e["event"] == "memory.ambient_skipped"]
    assert skipped
    assert "tea" not in str(logs)  # never log message or memory text
