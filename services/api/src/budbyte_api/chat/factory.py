"""Build the ChatService (graph + checkpointer + lock) for the api and the standalone worker."""

from __future__ import annotations

import secrets
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import InMemorySaver
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncEngine

from budbyte_api.chat.service import ChatService
from budbyte_api.commitments.service import CommitmentService
from budbyte_api.db import session_factory, session_scope
from budbyte_api.desktop.policy import signing_key
from budbyte_api.desktop.service import DesktopService
from budbyte_api.graphs import build_graph
from budbyte_api.graphs.checkpointer import open_checkpointer
from budbyte_api.graphs.state import Turn
from budbyte_api.llm.factory import build_gateway
from budbyte_api.llm.types import LLMGateway
from budbyte_api.memory.service import MemoryService
from budbyte_api.redis_keys import RedisKeys
from budbyte_api.settings import Settings, secret

Closer = Callable[[], Awaitable[None]]


def _now() -> datetime:
    return datetime.now(UTC)


def _embedder_ready(settings: Settings) -> bool:
    """Mirror of the gateway's choice: fake, or Cloudflare with both credentials set."""
    if settings.embed_provider == "fake":
        return True
    return bool(secret(settings.cloudflare_api_token) and settings.cloudflare_account_id)


async def build_chat_service(
    settings: Settings,
    redis: Redis,
    keys: RedisKeys,
    engine: AsyncEngine | None,
    *,
    gateway: LLMGateway | None = None,
) -> tuple[ChatService, Closer]:
    """Return the service and a ``close`` for what this call opened (pool, own gateway).

    With a database URL the graph checkpoints to Postgres. Without one it uses an in-memory
    saver: dev and test only (prod-like environments require the database anyway).
    """
    closers: list[Closer] = []
    gw: Any = gateway
    if gw is None:
        built = build_gateway(settings, redis, keys, engine)
        gw = built
        closers.append(built.aclose)
    saver: BaseCheckpointSaver[Any]
    db_url = secret(settings.database_url)
    if db_url:
        saver, pool = await open_checkpointer(db_url)
        closers.append(pool.close)
    else:
        saver = InMemorySaver()

    async def close() -> None:
        for fn in reversed(closers):
            await fn()

    async def load_history(user_id: UUID, limit: int) -> list[Turn]:
        # Late-bound: ``chat`` exists by the time this runs, and the memory layer never imports
        # ChatService. The memory layer uses UUIDs, the chat layer string ids.
        return await chat.history(str(user_id), limit, readable_only=True)

    todos = None
    memory = None
    desktop = None
    if engine is not None and db_url:
        todos = CommitmentService(session_scope(engine), redis, keys, _now)
        if signing_key(settings) is not None:
            access = settings.desktop_access
            desktop = DesktopService(session_scope(engine), redis, keys, access, _now)
        memory = MemoryService(
            session_factory(engine),
            gw,
            _embedder_ready(settings),
            redis,
            keys,
            _now,
            history_loader=load_history,
            episode_gap_minutes=settings.episode_gap_minutes,
        )
    graph = build_graph(
        gw,
        saver,
        canary=f"CANARY-{secrets.token_hex(8)}",
        clock=_now,
        memory=memory,
        todos=todos,
        desktop=desktop,
    )
    chat = ChatService(graph, redis, keys, memory=memory)
    return chat, close
