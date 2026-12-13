"""Recall eval (exit criterion): precision@5 >= 0.8 on the golden bank, against real pgvector.

Vectors are the REAL production embeddings (Cloudflare bge-small) precomputed into
`evals/sets/recall_vectors.jsonl` by `just eval-embed`, so CI needs no network. Skipped while
that file is absent; once it exists, any bank or query text without a vector fails the test.
"""

from __future__ import annotations

import os
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy import insert, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from budbyte_api.db import make_engine, session_factory
from budbyte_api.llm.embeddings import StaticEmbedder
from budbyte_api.memory.search import search
from budbyte_api.memory.store import normalise
from budbyte_api.migrate import run_migrations
from budbyte_api.models import Memory
from evals import recall
from evals.harness import EVALS_DIR, load_set

DB_URL = os.environ.get("BUDBYTE_TEST_DATABASE_URL")
REDIS_URL = os.environ.get("BUDBYTE_TEST_REDIS_URL")

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not (DB_URL and REDIS_URL), reason="integration env not configured"),
]

VECTORS = EVALS_DIR / "sets" / "recall_vectors.jsonl"
REPORT = EVALS_DIR / "reports" / "recall.json"
NOW = datetime(2026, 12, 13, 12, 0, tzinfo=UTC)
MIN_COS = 0.55  # same floor as production (memory.config.MIN_COS)
P_AT_5_GATE = 0.80


@pytest.fixture
async def engine() -> AsyncIterator[AsyncEngine]:
    assert DB_URL
    await run_migrations(DB_URL)
    eng = make_engine(DB_URL)
    try:
        yield eng
    finally:
        await eng.dispose()


async def test_recall_precision_at_5_meets_the_gate(engine: AsyncEngine) -> None:
    if not VECTORS.exists():
        pytest.skip("recall vectors missing: run `just eval-embed`")
    bank, queries = load_set("recall_bank"), load_set("recall")
    table = recall.load_vectors(VECTORS)
    missing = recall.missing_texts(bank, queries, table)
    assert not missing, f"{len(missing)} texts have no vector: run `just eval-embed`"
    embedder = StaticEmbedder(table)

    user = uuid.uuid4()
    async with engine.begin() as conn:
        await conn.execute(
            text("INSERT INTO users (id, display_name) VALUES (:u, 'recall-eval')"), {"u": user}
        )
    sessions = session_factory(engine)
    try:
        bank_ids = await _insert_bank(sessions, user, bank, embedder)
        ranked: dict[str, list[str]] = {}
        for q in queries:
            [qvec] = await embedder.embed([str(q["q"])])
            async with sessions() as db, db.begin():
                hits = await search(
                    db,
                    user_id=user,
                    query=str(q["q"]),
                    qvec=qvec,
                    k=5,
                    min_cos=MIN_COS,
                    touch=False,
                    now=NOW,
                )
            ranked[str(q["id"])] = [bank_ids[h.id] for h in hits]
    finally:
        async with engine.begin() as conn:  # memories cascade with the user
            await conn.execute(text("DELETE FROM users WHERE id = :u"), {"u": user})

    score = recall.score_recall(queries, ranked)
    recall.write_report(score, REPORT)
    assert score.p_at_5 >= P_AT_5_GATE, (
        f"p@5={score.p_at_5:.3f} mrr={score.mrr:.3f}; failures: {score.failures}"
    )


async def _insert_bank(
    factory: async_sessionmaker[AsyncSession],
    user: UUID,
    bank: list[dict[str, Any]],
    embedder: StaticEmbedder,
) -> dict[UUID, str]:
    """Insert every bank row (created_at = now - days_ago); returns db id -> bank id."""
    vectors = await embedder.embed([str(m["content"]) for m in bank])
    ids: dict[UUID, str] = {}
    async with factory() as db, db.begin():
        for m, vector in zip(bank, vectors, strict=True):
            content, digest = normalise(str(m["content"]))
            created = NOW - timedelta(days=int(m["days_ago"]))
            row_id = uuid.uuid4()
            await db.execute(
                insert(Memory).values(
                    id=row_id,
                    user_id=user,
                    kind=m["kind"],
                    content=content,
                    content_hash=digest,
                    source_channel="web",
                    trust="trusted",
                    embedding=vector,
                    embed_model=embedder.model,
                    salience=float(m["salience"]),
                    pinned=bool(m["pinned"]),
                    recall_count=int(m["recall_count"]),
                    created_at=created,
                    updated_at=created,
                )
            )
            ids[row_id] = str(m["id"])
    return ids
