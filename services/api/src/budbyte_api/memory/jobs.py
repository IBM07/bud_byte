"""Worker job handlers for memory ingestion (spec 4.6).

Delivery is at-least-once, so a rerun must be harmless: the store reinforces identical or
near-identical memories instead of duplicating them. Never log message text.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Protocol, cast
from uuid import UUID

import structlog
from redis.asyncio import Redis

from budbyte_api.llm.types import AllProvidersFailed, QuotaExhausted
from budbyte_api.memory.extract import worth_extracting
from budbyte_api.memory.types import Channel, OnTodos, Trust
from budbyte_api.queue import Job, Lane, enqueue
from budbyte_api.redis_keys import RedisKeys

log = structlog.get_logger()

PROPOSE_KINDS = frozenset({"person", "preference", "routine", "fact"})
PROPOSE_MIN_SALIENCE = 0.6
PROPOSE_LOCK_SECONDS = 86_400  # at most one profile proposal a day per user
BACKFILL_LIMIT = 20


class _Item(Protocol):
    @property
    def kind(self) -> str: ...
    @property
    def salience(self) -> float: ...
    @property
    def trust(self) -> str: ...


class _Outcome(Protocol):
    @property
    def action(self) -> str: ...


class _Saved(Protocol):
    @property
    def item(self) -> _Item: ...
    @property
    def outcome(self) -> _Outcome: ...


class IngestMemory(Protocol):
    async def backfill(self, user_id: UUID, limit: int = ...) -> int: ...

    async def extract_and_store(
        self,
        user_id: UUID,
        text: str,
        *,
        channel: Channel,
        message_id: str | None,
        trust: Trust,
        lane: Lane,
        timezone: str,
        at: datetime | None = None,
        on_todos: OnTodos | None = None,
    ) -> Sequence[_Saved]: ...


def _wants_proposal(saved: Sequence[_Saved]) -> bool:
    return any(
        s.item.trust == "trusted"
        and s.item.kind in PROPOSE_KINDS
        and s.item.salience >= PROPOSE_MIN_SALIENCE
        and s.outcome.action in ("inserted", "superseded")
        for s in saved
    )


async def handle_ingest(
    job: Job,
    memory: IngestMemory,
    redis: Redis,
    keys: RedisKeys,
    on_todos: OnTodos | None = None,
) -> None:
    """``on_todos`` adds the to-dos found; left out when the turn already handled them."""
    user_id = UUID(str(job["user_id"]))
    text = str(job.get("text") or "")
    await memory.backfill(user_id, BACKFILL_LIMIT)
    if job.get("skip_extract") or not worth_extracting(text):
        return
    # Fail closed: only the exact value "trusted" is trusted; a missing or odd value is not.
    trust: Trust = "trusted" if job.get("trust") == "trusted" else "untrusted"
    try:
        saved = await memory.extract_and_store(
            user_id,
            text,
            channel=cast(Channel, job.get("channel") or "web"),
            message_id=str(job["message_id"]) if job.get("message_id") else None,
            trust=trust,
            lane=Lane.INGEST,
            timezone=str(job.get("timezone") or "UTC"),  # jobs queued before this field: UTC
            at=datetime.fromisoformat(str(job["at"])) if job.get("at") else None,
            on_todos=on_todos if job.get("todos", True) else None,
        )
    except (QuotaExhausted, AllProvidersFailed) as exc:
        # Retrying would only burn quota; the message simply is not extracted.
        log.info("memory.ingest_skipped", reason=type(exc).__name__)
        return
    if not _wants_proposal(saved):
        return
    lock = keys.profile_propose_lock(str(user_id))
    if await redis.set(lock, "1", nx=True, ex=PROPOSE_LOCK_SECONDS):
        await enqueue(
            redis, keys, Lane.INGEST, {"type": "profile.propose", "user_id": str(user_id)}
        )
