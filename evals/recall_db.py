"""The recall eval's pgvector pipeline, shared by the real eval and its fake-vector smoke test.

Needs a migrated Postgres. Everything here goes through production code: `search` for ranking
and `normalise` for the stored content/hash, so the eval measures the real read path.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, cast
from uuid import UUID

from sqlalchemy import insert, text
from sqlalchemy.ext.asyncio import AsyncEngine

from budbyte_api.db import session_factory
from budbyte_api.llm.embeddings import StaticEmbedder
from budbyte_api.llm.rerank import StaticReranker
from budbyte_api.llm.types import EmbedResult, LLMGateway
from budbyte_api.memory.search import search
from budbyte_api.memory.service import MemoryService
from budbyte_api.memory.store import normalise
from budbyte_api.models import Memory
from budbyte_api.queue import Lane
from budbyte_api.redis_keys import RedisKeys
from evals import ambient, recall
from evals.harness import Example

NOW = datetime(2026, 12, 13, 12, 0, tzinfo=UTC)
MIN_COS = 0.55  # same floor as production (memory.config.MIN_COS)


async def run_recall_eval(
    engine: AsyncEngine,
    bank: Sequence[Example],
    queries: Sequence[Example],
    embedder: StaticEmbedder,
    *,
    report_path: Path,
) -> recall.RecallScore:
    """Insert the bank for a fresh user, search every query (k=5, touch=False), score, report."""
    user = uuid.uuid4()
    async with engine.begin() as conn:
        await conn.execute(
            text("INSERT INTO users (id, display_name) VALUES (:u, 'recall-eval')"), {"u": user}
        )
    try:
        bank_ids = await _insert_bank(engine, user, bank, embedder)
        sessions = session_factory(engine)
        ranked: dict[str, list[str]] = {}
        for q in queries:
            [qvec] = await embedder.embed([str(q["q"])])
            async with sessions() as db, db.begin():
                hits = await search(
                    db,
                    user_id=user,
                    query=str(q["q"]),
                    qvec=qvec,
                    k=recall.K,
                    min_cos=MIN_COS,
                    touch=False,
                    now=NOW,
                )
            ranked[str(q["id"])] = [bank_ids[h.id] for h in hits]
    finally:
        async with engine.begin() as conn:  # memories cascade with the user
            await conn.execute(text("DELETE FROM users WHERE id = :u"), {"u": user})
    score = recall.score_recall(queries, ranked)
    recall.write_report(score, report_path)
    return score


class _StaticGateway:
    """Just what `MemoryService.ambient` calls: recorded vectors and recorded rerank scores."""

    def __init__(self, embedder: StaticEmbedder, reranker: StaticReranker) -> None:
        self._embedder = embedder
        self._reranker = reranker

    async def embed(self, texts: list[str], *, user_id: str | None, lane: Lane) -> EmbedResult:
        vectors = await self._embedder.embed(texts)
        return EmbedResult(vectors=vectors, model=self._embedder.model, provider="static")

    async def rerank(self, query: str, texts: list[str], *, user_id: str | None) -> list[float]:
        return await self._reranker.rerank(query, texts)


async def run_ambient_eval(
    engine: AsyncEngine,
    bank: Sequence[Example],
    queries: Sequence[Example],
    embedder: StaticEmbedder,
    reranker: StaticReranker,
    *,
    report_path: Path,
) -> ambient.AmbientScore:
    """Insert the bank for a fresh user and run production `MemoryService.ambient` per message.

    Each message gets its own fresh bank: ambient counts kept memories as recalled, and that
    must not let one message change the ranking for the next.
    """
    kept: dict[str, list[str]] = {}
    for q in queries:
        user = uuid.uuid4()
        async with engine.begin() as conn:
            await conn.execute(
                text("INSERT INTO users (id, display_name) VALUES (:u, 'ambient-eval')"),
                {"u": user},
            )
        try:
            bank_ids = await _insert_bank(engine, user, bank, embedder)
            service = MemoryService(
                session_factory(engine),
                cast(LLMGateway, cast(Any, _StaticGateway(embedder, reranker))),
                True,
                cast(Any, None),  # redis: ambient never touches it
                RedisKeys("eval:"),
                lambda: NOW,
            )
            hits = await service.ambient(user, str(q["q"]))
            kept[str(q["id"])] = [bank_ids[h.id] for h in hits]
        finally:
            async with engine.begin() as conn:
                await conn.execute(text("DELETE FROM users WHERE id = :u"), {"u": user})
    score = ambient.score_ambient(queries, kept)
    ambient.write_report(score, report_path)
    return score


async def _insert_bank(
    engine: AsyncEngine, user: UUID, bank: Sequence[Example], embedder: StaticEmbedder
) -> dict[UUID, str]:
    """Insert every bank row (created_at = now - days_ago); returns db id -> bank id."""
    vectors = await embedder.embed([str(m["content"]) for m in bank])
    ids: dict[UUID, str] = {}
    async with session_factory(engine)() as db, db.begin():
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
