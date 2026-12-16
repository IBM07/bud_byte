from __future__ import annotations

import os
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from psycopg.rows import dict_row

from budbyte_api.graphs import Route, TurnDone, build_graph, history, run_turn
from budbyte_api.graphs.checkpointer import (
    POOL_OPTIONS,
    checkpoint_serde,
    open_checkpointer,
    setup_checkpointer,
    to_psycopg_conninfo,
)
from budbyte_api.llm.types import (
    EmbeddingUnavailable,
    EmbedResult,
    LLMRequest,
    LLMResult,
    RerankUnavailable,
    StreamDone,
    StreamEvent,
    TextDelta,
    Usage,
)
from budbyte_api.queue import Lane

DB_URL = os.environ.get("BUDBYTE_TEST_DATABASE_URL")


def test_pool_survives_neon_dropping_idle_connections() -> None:
    # Battle test 2026-12-01: after a few idle minutes GET /chat/messages failed with
    # "SSL connection has been closed unexpectedly": Neon had closed the pooled connection.
    from psycopg_pool import AsyncConnectionPool

    assert POOL_OPTIONS["check"] is AsyncConnectionPool.check_connection
    assert POOL_OPTIONS["min_size"] == 0  # let an idle Neon compute suspend
    assert POOL_OPTIONS["max_idle"] < 300  # close before Neon's 5 min idle cut-off


def test_serde_allows_route_without_the_unregistered_type_warning(
    caplog: pytest.LogCaptureFixture,
) -> None:
    # LangGraph warns (and will later refuse) to load unregistered types from a checkpoint.
    serde = checkpoint_serde()
    state = {"route": Route(intent="chat", confidence=0.9)}
    with caplog.at_level("WARNING"):
        assert serde.loads_typed(serde.dumps_typed(state)) == state
    assert "unregistered" not in caplog.text


def test_conninfo_strips_driver_and_keeps_ssl() -> None:
    info, kwargs = to_psycopg_conninfo(
        "postgresql+asyncpg://u:p@host.example/db?sslmode=require&channel_binding=require"
    )
    assert info == "postgresql://u:p@host.example/db?sslmode=require&channel_binding=require"
    assert kwargs["autocommit"] is True
    assert kwargs["row_factory"] is dict_row
    assert kwargs["prepare_threshold"] == 0


def test_conninfo_postgres_scheme_alias() -> None:
    info, _ = to_psycopg_conninfo("postgres://u:p@localhost:5432/db")
    assert info == "postgresql://u:p@localhost:5432/db"


def test_conninfo_neon_pooler_disables_prepared_statements() -> None:
    _, kwargs = to_psycopg_conninfo(
        "postgresql://u:p@ep-x-pooler.eu-central-1.aws.neon.tech/db?sslmode=verify-full"
    )
    assert kwargs["prepare_threshold"] is None


def test_conninfo_rejects_sslmode_typo_and_bad_scheme() -> None:
    with pytest.raises(ValueError, match="sslmode"):
        to_psycopg_conninfo("postgresql://u:p@h/db?sslmode=verify_full")
    with pytest.raises(ValueError, match="scheme"):
        to_psycopg_conninfo("mysql://u:p@h/db")


class _OneShot:
    async def complete(self, req: LLMRequest) -> LLMResult:
        route = Route(intent="chat", confidence=0.9)
        return LLMResult(route.model_dump_json(), route, "f", "m", "full", Usage(), 1)

    def stream(self, req: LLMRequest) -> AsyncIterator[StreamEvent]:
        async def gen() -> AsyncIterator[StreamEvent]:
            yield TextDelta("persisted")
            yield StreamDone(LLMResult("persisted", None, "f", "m", "full", Usage(), 1))

        return gen()

    async def validate_key(self, provider: str, api_key: str) -> bool:
        return True

    async def embed(self, texts: list[str], *, user_id: str | None, lane: Lane) -> EmbedResult:
        raise EmbeddingUnavailable("not available in this fake")

    async def rerank(self, query: str, texts: list[str], *, user_id: str | None) -> list[float]:
        raise RerankUnavailable("not available in this fake")


@pytest.mark.integration
@pytest.mark.skipif(not DB_URL, reason="BUDBYTE_TEST_DATABASE_URL not configured")
async def test_setup_idempotent_and_turn_persists() -> None:
    assert DB_URL
    await setup_checkpointer(DB_URL)
    await setup_checkpointer(DB_URL)  # second run is a no-op
    user = f"it-{uuid4().hex}"
    saver, pool = await open_checkpointer(DB_URL)
    try:
        graph = build_graph(
            _OneShot(),
            saver,
            canary="CANARY-x",
            clock=lambda: datetime.now(UTC),
        )
        events = [e async for e in run_turn(graph, user_id=user, channel="web", text="hello")]
        assert isinstance(events[-1], TurnDone)
        assert events[-1].text == "persisted"
        turns = await history(graph, user)
        assert [(t["role"], t["text"]) for t in turns] == [
            ("user", "hello"),
            ("buddy", "persisted"),
        ]
    finally:
        await pool.close()
    # a fresh pool (new process) reads the same thread back
    saver2, pool2 = await open_checkpointer(DB_URL)
    try:
        graph2 = build_graph(
            _OneShot(),
            saver2,
            canary="CANARY-x",
            clock=lambda: datetime.now(UTC),
        )
        assert len(await history(graph2, user)) == 2
    finally:
        await pool2.close()
