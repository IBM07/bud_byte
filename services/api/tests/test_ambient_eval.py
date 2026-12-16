"""Ambient recall eval (ADR 0008): ordinary chat turns surface the right memories, and nothing
on small talk or unrelated chat. Runs production `MemoryService.ambient` on real pgvector.

Vectors (`just eval-embed`) and rerank scores (`just eval-rerank`) are the REAL production
models, recorded once, so CI needs no network. The gate test skips while the scores file is
absent; the smoke test runs the same pipeline with fake vectors and fake scores.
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
from budbyte_api.llm.rerank import FakeReranker, StaticReranker
from budbyte_api.migrate import run_migrations
from evals import ambient, recall
from evals.harness import EVALS_DIR, load_set
from evals.recall_db import run_ambient_eval

DB_URL = os.environ.get("BUDBYTE_TEST_DATABASE_URL")
REDIS_URL = os.environ.get("BUDBYTE_TEST_REDIS_URL")

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not (DB_URL and REDIS_URL), reason="integration env not configured"),
]

VECTORS = EVALS_DIR / "sets" / "recall_vectors.jsonl"
SCORES = EVALS_DIR / "sets" / "ambient_scores.jsonl"
REPORT = EVALS_DIR / "reports" / "ambient.json"


@pytest.fixture
async def engine() -> AsyncIterator[AsyncEngine]:
    assert DB_URL
    await run_migrations(DB_URL)
    eng = make_engine(DB_URL)
    try:
        yield eng
    finally:
        await eng.dispose()


async def test_ambient_recall_meets_the_gates(engine: AsyncEngine) -> None:
    if not SCORES.exists():
        pytest.skip("rerank scores missing: run `just eval-rerank`")
    bank, queries = load_set("recall_bank"), load_set("ambient")
    table = recall.load_vectors(VECTORS)
    missing = recall.missing_texts(bank, queries, table)
    assert not missing, f"{len(missing)} texts have no vector: run `just eval-embed`"
    assert not ambient.missing_messages(SCORES, queries), "run `just eval-rerank`"
    reranker = ambient.reranker_for(SCORES, bank, queries)
    score = await run_ambient_eval(
        engine, bank, queries, StaticEmbedder(table), reranker, report_path=REPORT
    )
    detail = f"{score}"
    assert score.false_surface_rate <= ambient.FALSE_SURFACE_MAX, detail
    assert score.hit_rate >= ambient.HIT_RATE_MIN, detail


async def test_pipeline_runs_end_to_end_with_fake_models(
    engine: AsyncEngine, tmp_path: Path
) -> None:
    """No thresholds: fake models only prove the database path and the report work."""
    bank, queries = load_set("recall_bank"), load_set("ambient")
    texts = [str(m["content"]) for m in bank] + [str(q["q"]) for q in queries]
    vectors = await FakeEmbedder().embed(texts)
    table = {recall.sha(t): v for t, v in zip(texts, vectors, strict=True)}
    fake = FakeReranker()
    scores: dict[str, float] = {}
    for q in queries:
        contents = [str(m["content"]) for m in bank]
        for content, s in zip(contents, await fake.rerank(str(q["q"]), contents), strict=True):
            scores[StaticReranker.key(str(q["q"]), content)] = s
    report = tmp_path / "ambient.json"
    score = await run_ambient_eval(
        engine, bank, queries, StaticEmbedder(table), StaticReranker(scores), report_path=report
    )
    assert score.n_related == sum(1 for q in queries if q["relevant"])
    assert score.hit_rate > 0.0  # some related messages share words with their memory
    assert json.loads(report.read_text(encoding="utf-8"))["n_negative"] == score.n_negative
