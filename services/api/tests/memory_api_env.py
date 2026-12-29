"""In-memory MemoryService stand-in + app harness for the ticket 08 route tests (no database)."""

from __future__ import annotations

from collections.abc import AsyncGenerator, AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

import fakeredis
import httpx
from asgi_lifespan import LifespanManager
from fastapi import FastAPI
from pydantic import SecretStr

from budbyte_api.auth.deps import current_user
from budbyte_api.deps import get_db
from budbyte_api.graphs.state import EpisodeCard
from budbyte_api.main import create_app
from budbyte_api.memory.profile import (
    ProfileRevisionRow,
    ProfileView,
    ProposalNotFound,
    StaleProposal,
    VersionConflict,
)
from budbyte_api.memory.store import InvalidMemory, decode_cursor, encode_cursor
from budbyte_api.memory.types import DuplicateMemory, MemoryView, Recalled
from budbyte_api.settings import Settings

WEB = "http://localhost:3000"
T0 = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)


class FakeProfiles:
    def __init__(self) -> None:
        self.data: dict[UUID, tuple[str, int]] = {}
        self.proposals: dict[UUID, dict[UUID, ProfileRevisionRow]] = {}
        self.stale: set[UUID] = set()
        self.applied: list[tuple[UUID, UUID]] = []
        self.dismissed: list[tuple[UUID, UUID]] = []

    def propose(self, user_id: UUID, after: str = "new profile") -> UUID:
        rid = uuid4()
        self.proposals.setdefault(user_id, {})[rid] = ProfileRevisionRow(
            rid, "budbyte", "proposed", "because", "", after, T0
        )
        return rid

    def _pending(self, user_id: UUID) -> ProfileRevisionRow | None:
        return next(iter(self.proposals.get(user_id, {}).values()), None)

    async def get(self, user_id: UUID) -> ProfileView:
        md, version = self.data.get(user_id, ("", 0))
        return ProfileView(md, version, T0 if version else None, self._pending(user_id), [])

    async def save(self, user_id: UUID, markdown: str, expected_version: int) -> ProfileView:
        _, version = self.data.get(user_id, ("", 0))
        if expected_version != version:
            raise VersionConflict
        self.data[user_id] = (markdown, version + 1)
        return await self.get(user_id)

    async def apply(self, user_id: UUID, revision_id: UUID) -> ProfileView:
        if revision_id not in self.proposals.get(user_id, {}):
            raise ProposalNotFound
        if revision_id in self.stale:
            self.proposals[user_id].pop(revision_id)
            raise StaleProposal
        row = self.proposals[user_id].pop(revision_id)
        self.applied.append((user_id, revision_id))
        self.data[user_id] = (row.after, self.data.get(user_id, ("", 0))[1] + 1)
        return await self.get(user_id)

    async def dismiss(self, user_id: UUID, revision_id: UUID) -> None:
        if revision_id not in self.proposals.get(user_id, {}):
            raise ProposalNotFound
        self.proposals[user_id].pop(revision_id)
        self.dismissed.append((user_id, revision_id))


class FakeEpisodes:
    def __init__(self) -> None:
        self.cards: dict[UUID, EpisodeCard] = {}
        self.calls: list[UUID] = []
        self.dropped: list[UUID] = []

    async def drop_summaries(self, user_id: UUID, *, since: datetime) -> None:
        self.dropped.append(user_id)

    async def where_was_i(self, user_id: UUID, now: datetime) -> EpisodeCard | None:
        self.calls.append(user_id)
        return self.cards.get(user_id)


@dataclass
class FakeMemory:
    rows: dict[UUID, dict[UUID, MemoryView]] = field(default_factory=lambda: {})
    profiles: FakeProfiles = field(default_factory=FakeProfiles)
    episodes: FakeEpisodes = field(default_factory=FakeEpisodes)
    recalls: list[dict[str, Any]] = field(default_factory=lambda: [])
    list_calls: list[str | None] = field(default_factory=lambda: [])
    list_error: Exception | None = None
    superseded: set[UUID] = field(default_factory=lambda: set())

    def seed(self, user_id: UUID, content: str, *, created_offset: int = 0) -> MemoryView:
        view = MemoryView(
            uuid4(), "fact", content, "trusted", "web", False, 0.7, 0,
            T0 + timedelta(seconds=created_offset), None, 0.5, True,
        )  # fmt: skip
        self.rows.setdefault(user_id, {})[view.id] = view
        return view

    async def list_memories(
        self, user_id: UUID, *, limit: int = 50, cursor: str | None = None, kind: str | None = None
    ) -> tuple[list[MemoryView], str | None]:
        self.list_calls.append(cursor)
        if self.list_error is not None:
            raise self.list_error
        items = sorted(
            self.rows.get(user_id, {}).values(), key=lambda m: (m.created_at, m.id), reverse=True
        )
        if kind:
            items = [m for m in items if m.kind == kind]
        if cursor is not None:
            at, last = decode_cursor(cursor)
            items = [m for m in items if (m.created_at, m.id) < (at, last)]
        page = items[:limit]
        more = len(items) > limit
        return page, encode_cursor(page[-1].created_at, page[-1].id) if more else None

    async def recall(self, user_id: UUID, query: str, **kw: Any) -> list[Recalled]:
        self.recalls.append({"user_id": user_id, "query": query, **kw})
        hits = [
            m for m in self.rows.get(user_id, {}).values() if query.lower() in m.content.lower()
        ]
        return [
            Recalled(m.id, m.kind, m.content, m.trust, m.source_channel, m.pinned, m.created_at,
                     m.last_recalled_at, m.strength, 0.9, 0.8)
            for m in hits[: kw["k"]]
        ]  # fmt: skip

    async def add_manual(self, user_id: UUID, content: str, kind: Any, **kw: Any) -> MemoryView:
        if not content.strip():
            raise InvalidMemory("empty")
        return replace(self.seed(user_id, content), kind=kind)

    async def edit(
        self, user_id: UUID, memory_id: UUID, *, content: str | None = None,
        kind: Any = None, pinned: bool | None = None,
    ) -> MemoryView | None:  # fmt: skip
        mine = self.rows.get(user_id, {})
        row = mine.get(memory_id)
        if row is None:
            return None
        if content is not None:
            if not content.strip():
                raise InvalidMemory("empty")
            if any(m.content == content and m.id != memory_id for m in mine.values()):
                raise DuplicateMemory
        new = MemoryView(
            row.id, kind or row.kind, content if content is not None else row.content, row.trust,
            row.source_channel, row.pinned if pinned is None else pinned, row.salience,
            row.recall_count, row.created_at, row.last_recalled_at, row.strength, row.embedded,
        )  # fmt: skip
        mine[memory_id] = new
        return new

    async def find(self, user_id: UUID, ids: list[UUID]) -> list[MemoryView]:
        mine = self.rows.get(user_id, {})
        return [mine[i] for i in ids if i in mine]

    async def existing(self, user_id: UUID, ids: list[UUID]) -> set[UUID]:
        return {i for i in ids if i in self.rows.get(user_id, {}) or i in self.superseded}

    async def first_saved(self, user_id: UUID, ids: list[UUID]) -> datetime | None:
        return min((m.created_at for m in await self.find(user_id, ids)), default=None)

    async def forget(self, user_id: UUID, ids: list[UUID]) -> int:
        mine = self.rows.get(user_id, {})
        gone = [i for i in ids if i in mine]
        for i in gone:
            del mine[i]
        return len(gone)


class Harness:
    def __init__(self, client: httpx.AsyncClient, app: FastAPI, memory: FakeMemory) -> None:
        self.client, self.app, self.memory = client, app, memory
        self.user = SimpleNamespace(id=uuid4(), timezone="UTC")
        self.other = SimpleNamespace(id=uuid4(), timezone="UTC")
        self.current = self.user
        app.dependency_overrides[current_user] = self._who

    async def _who(self) -> Any:
        return self.current

    def hdr(self) -> dict[str, str]:
        return {"Origin": WEB}


@asynccontextmanager
async def harness() -> AsyncGenerator[Harness]:
    settings = Settings(
        environment="test",
        database_url=None,
        sentry_dsn=None,
        run_migrations_on_startup=False,
        redis_url=SecretStr("redis://unused:6379/0"),
        web_origin=WEB,
    )
    redis = fakeredis.FakeAsyncRedis(decode_responses=True)
    app = create_app(settings, redis=redis)

    async def fake_db() -> AsyncIterator[object]:
        yield object()

    app.dependency_overrides[get_db] = fake_db
    memory = FakeMemory()
    async with LifespanManager(app):
        app.state.memory = memory
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            yield Harness(client, app, memory)
