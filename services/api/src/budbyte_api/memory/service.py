"""MemoryService: the one object the graph, worker, routes and Telegram use (spec 4.7).

Each method opens its own session and commits on success. Embedding trouble never reaches
callers: recall falls back to keyword-only search, writes store a NULL embedding that
``missing_embeddings`` back-fills later. Database errors do propagate (the graph node
catches them). ``save_from_message`` arrives in later tickets.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from uuid import UUID

import structlog
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from budbyte_api.llm.types import EmbeddingUnavailable, EmbedResult, LLMGateway, QuotaExhausted
from budbyte_api.memory import store as memory_store
from budbyte_api.memory.config import MIN_COS
from budbyte_api.memory.episodes import EpisodeTracker, HistoryLoader, PgEpisodeStore
from budbyte_api.memory.profile import PgProfileStore, ProfileService
from budbyte_api.memory.search import search
from budbyte_api.memory.types import (
    Channel,
    DuplicateMemory,
    Kind,
    MemoryView,
    NewMemory,
    Recalled,
)
from budbyte_api.queue import Lane
from budbyte_api.redis_keys import RedisKeys

log = structlog.get_logger()

MANUAL_SALIENCE = 0.7  # something the user typed in themselves matters


class MemoryService:
    def __init__(
        self,
        sessions: async_sessionmaker[AsyncSession],
        gateway: LLMGateway,
        embedder_ready: bool,
        redis: Redis,
        keys: RedisKeys,
        clock: Callable[[], datetime],
        *,
        history_loader: HistoryLoader | None = None,
        episode_gap_minutes: int = 120,
    ) -> None:
        self._sessions = sessions
        self._gateway = gateway
        self._embedder_ready = embedder_ready
        self._redis = redis
        self._keys = keys
        self._clock = clock
        self.episodes = EpisodeTracker(
            PgEpisodeStore(sessions),
            gateway,
            clock,
            gap_minutes=episode_gap_minutes,
            history_loader=history_loader,
        )
        self.profiles = ProfileService(PgProfileStore(sessions), gateway, clock)

    async def embed_texts(self, user_id: UUID, texts: list[str], lane: Lane) -> EmbedResult | None:
        """Embed ``texts``, or None when embeddings are unavailable for any reason."""
        if not self._embedder_ready or not texts:
            return None
        try:
            return await self._gateway.embed(texts, user_id=str(user_id), lane=lane)
        except (EmbeddingUnavailable, QuotaExhausted):
            log.info("memory.embed_unavailable", count=len(texts))
            return None

    async def recall(
        self,
        user_id: UUID,
        query: str,
        *,
        k: int,
        min_cos: float = MIN_COS,
        touch: bool = True,
        lane: Lane = Lane.INTERACTIVE,
    ) -> list[Recalled]:
        embedded = await self.embed_texts(user_id, [query], lane)
        async with self._sessions() as db, db.begin():
            hits = await search(
                db,
                user_id=user_id,
                query=query,
                qvec=embedded.vectors[0] if embedded else None,
                k=k,
                min_cos=min_cos,
                touch=touch,
                now=self._clock(),
            )
        log.info("memory.recalled", count=len(hits), keyword_only=embedded is None)
        return hits

    async def add_manual(
        self, user_id: UUID, content: str, kind: Kind, *, channel: Channel = "web"
    ) -> MemoryView:
        """Save something the user typed in. Merges only with identical text (no vector dedupe)."""
        clean, _ = memory_store.require_content(content)
        embedded = await self.embed_texts(user_id, [clean], Lane.INTERACTIVE)
        item = NewMemory(
            kind=kind,
            content=content,
            salience=MANUAL_SALIENCE,
            trust="trusted",
            source_channel=channel,
        )
        now = self._clock()
        async with self._sessions() as db, db.begin():
            [outcome] = await memory_store.store(
                db,
                user_id=user_id,
                items=[item],
                vectors=[embedded.vectors[0] if embedded else None],
                now=now,
                embed_model=embedded.model if embedded else None,
                vector_dedupe=False,
            )
            row = await memory_store.get(db, user_id, outcome.id)
            assert row is not None  # just written in this transaction
            return memory_store.view(row, now)

    async def edit(
        self,
        user_id: UUID,
        memory_id: UUID,
        *,
        content: str | None = None,
        kind: Kind | None = None,
        pinned: bool | None = None,
    ) -> MemoryView | None:
        """Update a memory; None when it does not exist. Raises ``DuplicateMemory`` when the
        new text matches another active memory."""
        embedded = None
        if content is not None:
            clean, _ = memory_store.require_content(content)
            async with self._sessions() as db, db.begin():
                current = await memory_store.get(db, user_id, memory_id)
            if current is None:
                return None
            if clean != current.content:  # unchanged text keeps its embedding
                embedded = await self.embed_texts(user_id, [clean], Lane.INTERACTIVE)
        now = self._clock()
        async with self._sessions() as db, db.begin():
            row = await memory_store.update_memory(
                db,
                user_id,
                memory_id,
                now=now,
                content=content,
                kind=kind,
                pinned=pinned,
                embedding=embedded.vectors[0] if embedded else None,
                embed_model=embedded.model if embedded else None,
            )
            return None if row is None else memory_store.view(row, now)

    async def forget(self, user_id: UUID, ids: list[UUID]) -> int:
        async with self._sessions() as db, db.begin():
            count = await memory_store.delete_memories(db, user_id, ids)
        log.info("memory.forgotten", count=count)
        return count

    async def list_memories(
        self, user_id: UUID, *, limit: int = 50, cursor: str | None = None, kind: str | None = None
    ) -> tuple[list[MemoryView], str | None]:
        now = self._clock()
        async with self._sessions() as db, db.begin():
            rows, next_cursor = await memory_store.list_memories(
                db, user_id, limit=limit, cursor=cursor, kind=kind
            )
            return [memory_store.view(r, now) for r in rows], next_cursor


__all__ = ["DuplicateMemory", "MemoryService"]
