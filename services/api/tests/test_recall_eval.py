"""Recall eval (exit criterion): precision@5 >= 0.8 on the golden bank, against real pgvector.

Vectors are the REAL production embeddings (Cloudflare bge-small) precomputed into
`evals/sets/recall_vectors.jsonl` by `just eval-embed`, so CI needs no network. The gate test
skips while that file is absent; once it exists, any bank or query text without a vector fails.
The smoke test runs the very same pipeline with FakeEmbedder vectors, so the database path is
exercised in CI even before the real vectors are committed.
"""

from __future__ import annotations

import json
import os
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine

from budbyte_api.db import make_engine
from budbyte_api.llm.embeddings import FakeEmbedder, StaticEmbedder
from budbyte_api.migrate import run_migrations
from evals import recall
from evals.harness import EVALS_DIR, load_set
from evals.recall_db import run_recall_eval

DB_URL = os.environ.get("BUDBYTE_TEST_DATABASE_URL")
REDIS_URL = os.environ.get("BUDBYTE_TEST_REDIS_URL")

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not (DB_URL and REDIS_URL), reason="integration env not configured"),
]

VECTORS = EVALS_DIR / "sets" / "recall_vectors.jsonl"
REPORT = EVALS_DIR / "reports" / "recall.json"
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
    score = await run_recall_eval(engine, bank, queries, StaticEmbedder(table), report_path=REPORT)
    assert score.p_at_5 >= P_AT_5_GATE, (
        f"p@5={score.p_at_5:.3f} mrr={score.mrr:.3f}; failures: {score.failures}"
    )


async def test_pipeline_runs_end_to_end_with_fake_vectors(
    engine: AsyncEngine, tmp_path: Path
) -> None:
    """No threshold: fake vectors only prove inserts, search and report work on real Postgres."""
    bank, queries = load_set("recall_bank"), load_set("recall")
    texts = [str(m["content"]) for m in bank] + [str(q["q"]) for q in queries]
    vectors = await FakeEmbedder().embed(texts)
    table = {recall.sha(t): v for t, v in zip(texts, vectors, strict=True)}
    report = tmp_path / "recall.json"
    score = await run_recall_eval(engine, bank, queries, StaticEmbedder(table), report_path=report)
    assert score.n == len(queries)
    assert 0.0 < score.p_at_5 <= 1.0  # some queries share words with their memory
    assert 0.0 < score.mrr <= 1.0
    data = json.loads(report.read_text(encoding="utf-8"))
    assert set(data) == {"p_at_5", "mrr", "n", "failures"}
    assert data["n"] == len(queries)
