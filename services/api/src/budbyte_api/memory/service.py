"""MemoryService: the one object the graph, worker, routes and Telegram use (spec 4.7).

Each method opens its own session and commits on success. Embedding trouble never reaches
callers: recall falls back to keyword-only search, writes store a NULL embedding that
``missing_embeddings`` back-fills later. Database errors do propagate (the graph node
catches them). ``extract_and_store`` / ``save_from_message`` are the shared extract-and-store
path (ingest job and the explicit "remember this").
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

import structlog
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from budbyte_api.llm.types import (
    EmbeddingUnavailable,
    EmbedResult,
    LLMGateway,
    QuotaExhausted,
    RerankUnavailable,
)
from budbyte_api.memory import store as memory_store
from budbyte_api.memory.config import (
    AMBIENT_CANDIDATES,
    AMBIENT_K,
    AMBIENT_MIN_SCORE,
    MIN_COS,
)
from budbyte_api.memory.episodes import EpisodeTracker, HistoryLoader, PgEpisodeStore
from budbyte_api.memory.extract import ExtractedMemory, extract, is_small_talk
from budbyte_api.memory.profile import PgProfileStore, ProfileService
from budbyte_api.memory.search import search, touch_memories
from budbyte_api.memory.types import (
    Channel,
    DuplicateMemory,
    Kind,
    MemoryView,
    NewMemory,
    OnTodos,
    Recalled,
    StoreOutcome,
    Trust,
)
from budbyte_api.queue import Lane
from budbyte_api.redis_keys import RedisKeys
from budbyte_api.timezones import zone_of

log = structlog.get_logger()

MANUAL_SALIENCE = 0.7  # something the user typed in themselves matters
EXISTING_SHOWN = 3  # memories shown to the extractor so it can supersede one
EXISTING_FETCH = 15  # candidates fetched in a trusted turn so 3 trusted ones survive the filter


@dataclass(frozen=True, slots=True)
class Saved:
    """One extracted item and what the store did with it."""

    item: NewMemory
    outcome: StoreOutcome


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
            redis=redis,
            keys=keys,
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

    async def backfill(self, user_id: UUID, limit: int = 20) -> int:
        """Embed active memories that were stored without a vector. Returns how many."""
        async with self._sessions() as db, db.begin():
            missing = await memory_store.missing_embeddings(db, user_id, limit)
        if not missing:
            return 0
        embedded = await self.embed_texts(user_id, [c for _, c, _ in missing], Lane.INGEST)
        if embedded is None:
            return 0
        async with self._sessions() as db, db.begin():
            written = 0
            for (memory_id, _, digest), vector in zip(missing, embedded.vectors, strict=True):
                if await memory_store.set_embedding(
                    db, user_id, memory_id, vector, embedded.model, digest
                ):
                    written += 1
        log.info("memory.backfilled", count=written)
        return written

    async def extract_and_store(
        self,
        user_id: UUID,
        text: str,
        *,
        channel: Channel,
        message_id: str | None,
        trust: Trust,
        lane: Lane,
        timezone: str = "UTC",
        at: datetime | None = None,
        on_todos: OnTodos | None = None,
    ) -> list[Saved]:
        """Extract durable memories from one message and store them.

        ``on_todos`` receives the to-dos the same call found, after the memories are stored.
        Only for trusted text: someone else's words never become the user's to-dos.

        ``QuotaExhausted`` / ``AllProvidersFailed`` from extraction propagate: the caller
        decides (the ingest job skips, an explicit save tells the user). ``timezone`` is the user's
        IANA zone: "today" in the prompt is their local date, not the server's. ``at`` is when the
        message was sent (default now): a job that runs after midnight must not move "tomorrow"."""
        # Deliberately keyword-only when embedding is down (spec 4.6 step 3 says existing=[]):
        # keyword hits still let a correction supersede.
        embedded = await self.embed_texts(user_id, [text], lane)
        # A trusted turn must not be able to supersede an untrusted row through the extractor
        # (that would launder it into a trusted one), so it only ever sees trusted rows.
        trusted_turn = trust == "trusted"
        existing = await self._search(
            user_id,
            text,
            embedded,
            k=EXISTING_FETCH if trusted_turn else EXISTING_SHOWN,
            min_cos=MIN_COS,
            touch=False,
        )
        if trusted_turn:
            existing = [h for h in existing if h.trust == "trusted"][:EXISTING_SHOWN]
        now = self._clock()
        extraction = await extract(
            self._gateway,
            text,
            existing,
            user_id=str(user_id),
            lane=lane,
            today=(at or now).astimezone(zone_of(timezone)).date().isoformat(),
        )
        saved = await self._store_found(
            user_id,
            extraction.memories,
            channel=channel,
            message_id=message_id,
            trust=trust,
            lane=lane,
            now=now,
        )
        if on_todos is not None and trusted_turn and extraction.commitments:
            await on_todos(extraction.commitments)
        return saved

    async def _store_found(
        self,
        user_id: UUID,
        found: Sequence[ExtractedMemory],
        *,
        channel: Channel,
        message_id: str | None,
        trust: Trust,
        lane: Lane,
        now: datetime,
    ) -> list[Saved]:
        if not found:
            return []
        items = [
            NewMemory(
                kind=f.kind,
                content=f.content,
                salience=f.salience,
                trust=trust,
                source_channel=channel,
                source_message_id=message_id,
                supersedes=UUID(f.supersedes) if f.supersedes else None,
            )
            for f in found
        ]
        vectors = await self.embed_texts(user_id, [i.content for i in items], lane)
        async with self._sessions() as db, db.begin():
            outcomes = await memory_store.store(
                db,
                user_id=user_id,
                items=items,
                vectors=list(vectors.vectors) if vectors else [None] * len(items),
                now=now,
                embed_model=vectors.model if vectors else None,
            )
        log.info("memory.saved", count=len(outcomes))
        return [Saved(i, o) for i, o in zip(items, outcomes, strict=True)]

    async def save_from_message(
        self,
        user_id: UUID,
        text: str,
        *,
        channel: Channel,
        message_id: str | None,
        trust: Trust,
        lane: Lane,
        timezone: str = "UTC",
    ) -> list[StoreOutcome]:
        saved = await self.extract_and_store(
            user_id,
            text,
            channel=channel,
            message_id=message_id,
            trust=trust,
            lane=lane,
            timezone=timezone,
        )
        return [s.outcome for s in saved]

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
        hits = await self._search(user_id, query, embedded, k=k, min_cos=min_cos, touch=touch)
        log.info("memory.recalled", count=len(hits), keyword_only=embedded is None)
        return hits

    async def ambient(self, user_id: UUID, text: str) -> list[Recalled]:
        """Memories worth showing the buddy on an ordinary chat turn (ADR 0008).

        Hybrid search finds candidates; the cross-encoder keeps only those that are about this
        message. Fails safe: small talk, no candidates, or any reranker trouble returns nothing,
        because a missing memory costs less than a wrong one ("hi" -> "how's your tea?").
        Only the kept memories count as recalled.
        """
        if is_small_talk(text):
            log.info("memory.ambient_skipped", reason="small_talk")
            return []
        hits = await self.recall(user_id, text, k=AMBIENT_CANDIDATES, touch=False)
        if not hits:
            return []
        try:
            scores = await self._gateway.rerank(
                text, [h.content for h in hits], user_id=str(user_id)
            )
        except (RerankUnavailable, QuotaExhausted) as exc:
            log.info("memory.ambient_skipped", reason=type(exc).__name__, candidates=len(hits))
            return []
        ranked = sorted(zip(scores, hits, strict=True), key=lambda pair: pair[0], reverse=True)
        kept = [h for score, h in ranked if score >= AMBIENT_MIN_SCORE][:AMBIENT_K]
        if kept:
            still = await self.touch(user_id, [h.id for h in kept])
            kept = [h for h in kept if h.id in still]  # one may be forgotten meanwhile
        log.info("memory.ambient", candidates=len(hits), kept=len(kept))
        return kept

    async def touch(self, user_id: UUID, ids: list[UUID]) -> set[UUID]:
        async with self._sessions() as db, db.begin():
            return await touch_memories(db, user_id, ids, self._clock())

    async def _search(
        self,
        user_id: UUID,
        query: str,
        embedded: EmbedResult | None,
        *,
        k: int,
        min_cos: float,
        touch: bool,
    ) -> list[Recalled]:
        async with self._sessions() as db, db.begin():
            return await search(
                db,
                user_id=user_id,
                query=query,
                qvec=embedded.vectors[0] if embedded else None,
                k=k,
                min_cos=min_cos,
                touch=touch,
                now=self._clock(),
            )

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
            found = await memory_store.get(db, user_id, outcome.id)
            assert found is not None  # just written in this transaction
            return memory_store.view(found[0], now, embedded=found[1])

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
            if clean != current[0].content:  # unchanged text keeps its embedding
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
            return None if row is None else memory_store.view(row[0], now, embedded=row[1])

    async def find(self, user_id: UUID, ids: list[UUID]) -> list[MemoryView]:
        """The ones that still exist, in the order asked."""
        if not ids:
            return []
        now = self._clock()
        async with self._sessions() as db, db.begin():
            rows = await memory_store.get_many(db, user_id, ids)
            return [memory_store.view(m, now, embedded=embedded) for m, embedded in rows]

    async def first_saved(self, user_id: UUID, ids: list[UUID]) -> datetime | None:
        async with self._sessions() as db, db.begin():
            return await memory_store.first_saved(db, user_id, ids)

    async def existing(self, user_id: UUID, ids: list[UUID]) -> set[UUID]:
        """The ones still stored, also when a correction replaced them."""
        async with self._sessions() as db, db.begin():
            return await memory_store.existing_ids(db, user_id, ids)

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
            return [memory_store.view(r, now, embedded=e) for r, e in rows], next_cursor


__all__ = ["DuplicateMemory", "MemoryService"]
