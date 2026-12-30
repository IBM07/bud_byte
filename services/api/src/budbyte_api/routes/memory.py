"""Memories API: list, search, add, edit, forget (spec 4.12). Content is never logged."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator, model_validator

from budbyte_api.auth.deps import current_user
from budbyte_api.auth.rate import check_rate
from budbyte_api.chat.forget import forget_memories
from budbyte_api.chat.service import TurnBusy
from budbyte_api.memory.service import MemoryService
from budbyte_api.memory.store import InvalidMemory, decode_cursor
from budbyte_api.memory.types import DuplicateMemory, Kind, MemoryView, Recalled
from budbyte_api.models import User
from budbyte_api.queue import Job, Lane, enqueue

router = APIRouter(tags=["memory"])

MEMORY_WRITE_LIMIT = 60  # per user per rate window, shared by every memory/profile mutation
MEMORY_WRITE_SCOPE = "memwrite"
MEMORY_WRITE_WINDOW = 60  # seconds: a true 60 per minute
MEMORY_SEARCH_SCOPE = "memsearch"
MEMORY_SEARCH_LIMIT = 30  # per user per minute: every search spends an embedding call
MAX_CONTENT = 300

CurrentUser = Annotated[User, Depends(current_user)]


class MemoryOut(BaseModel):
    id: UUID
    kind: Kind
    content: str
    source: str
    trust: str
    strength: float
    pinned: bool
    created_at: datetime
    last_recalled_at: datetime | None


class MemorySearchOut(MemoryOut):
    score: float


class MemoryPage(BaseModel):
    items: list[MemoryOut]
    next_cursor: str | None


class MemoryIn(BaseModel):
    content: str = Field(min_length=1, max_length=MAX_CONTENT)
    kind: Kind


class MemoryPatch(BaseModel):
    content: str | None = Field(default=None, min_length=1, max_length=MAX_CONTENT)
    kind: Kind | None = None
    pinned: bool | None = None

    @field_validator("content", "kind", "pinned", mode="before")
    @classmethod
    def _no_explicit_null(cls, value: object) -> object:
        if value is None:
            raise ValueError("must not be null")
        return value

    @model_validator(mode="after")
    def _at_least_one(self) -> MemoryPatch:
        if not self.model_fields_set:
            raise ValueError("send at least one of content, kind, pinned")
        return self


def memory_service(request: Request) -> MemoryService:
    memory: MemoryService | None = getattr(request.app.state, "memory", None)
    if memory is None:
        raise HTTPException(status_code=503, detail="memory is not available")
    return memory


Memory = Annotated[MemoryService, Depends(memory_service)]


async def limit_writes(request: Request, user: User) -> None:
    """One shared bucket per user, so editing, adding and profile saves count together."""
    await check_rate(
        request, MEMORY_WRITE_SCOPE, str(user.id), MEMORY_WRITE_LIMIT, window=MEMORY_WRITE_WINDOW
    )


def _out(m: MemoryView) -> MemoryOut:
    return MemoryOut(
        id=m.id,
        kind=m.kind,  # type: ignore[arg-type]  # the store only writes valid kinds
        content=m.content,
        source=m.source_channel,
        trust=m.trust,
        strength=m.strength,
        pinned=m.pinned,
        created_at=m.created_at,
        last_recalled_at=m.last_recalled_at,
    )


def _search_out(m: Recalled) -> MemorySearchOut:
    return MemorySearchOut(
        id=m.id,
        kind=m.kind,  # type: ignore[arg-type]
        content=m.content,
        source=m.source_channel,
        trust=m.trust,
        strength=m.strength,
        pinned=m.pinned,
        created_at=m.created_at,
        last_recalled_at=m.last_recalled_at,
        score=m.score,
    )


@router.get("/memories", response_model=MemoryPage)
async def list_memories(
    user: CurrentUser,
    memory: Memory,
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
    cursor: str | None = None,
    kind: Kind | None = None,
) -> MemoryPage:
    if cursor is not None:
        try:
            decode_cursor(cursor)
        except ValueError:
            raise HTTPException(status_code=422, detail="invalid cursor") from None
    items, next_cursor = await memory.list_memories(user.id, limit=limit, cursor=cursor, kind=kind)
    return MemoryPage(items=[_out(m) for m in items], next_cursor=next_cursor)


@router.get("/memories/search", response_model=list[MemorySearchOut])
async def search_memories(
    request: Request,
    user: CurrentUser,
    memory: Memory,
    q: Annotated[str, Query(min_length=1, max_length=500)],
    k: Annotated[int, Query(ge=1, le=20)] = 10,
) -> list[MemorySearchOut]:
    await check_rate(
        request,
        MEMORY_SEARCH_SCOPE,
        str(user.id),
        MEMORY_SEARCH_LIMIT,
        window=MEMORY_WRITE_WINDOW,
    )
    # touch=False: browsing the Memory screen must not make a memory look recently used.
    hits = await memory.recall(user.id, q, k=k, touch=False)
    return [_search_out(h) for h in hits]


@router.post(
    "/memories",
    status_code=201,
    response_model=MemoryOut,
)
async def create_memory(
    body: MemoryIn, request: Request, user: CurrentUser, memory: Memory
) -> MemoryOut:
    await limit_writes(request, user)
    try:
        created = await memory.add_manual(user.id, body.content, body.kind, channel="web")
    except InvalidMemory:
        raise HTTPException(status_code=422, detail="memory is empty") from None
    return _out(created)


@router.patch(
    "/memories/{memory_id}",
    response_model=MemoryOut,
    responses={409: {"model": dict[str, str]}},
)
async def patch_memory(
    memory_id: UUID, body: MemoryPatch, request: Request, user: CurrentUser, memory: Memory
) -> MemoryOut | JSONResponse:
    await limit_writes(request, user)
    try:
        edited = await memory.edit(
            user.id, memory_id, content=body.content, kind=body.kind, pinned=body.pinned
        )
    except DuplicateMemory:
        return JSONResponse(status_code=409, content={"error": "duplicate"})
    except InvalidMemory:
        raise HTTPException(status_code=422, detail="memory is empty") from None
    if edited is None:
        raise HTTPException(status_code=404, detail="memory not found")
    return _out(edited)


@router.delete(
    "/memories/{memory_id}",
    status_code=204,
    response_class=Response,
    responses={
        202: {"description": "A reply is being written; the memory is deleted right after it."},
        409: {"description": "A reply is being written; nothing was deleted."},
    },
)
async def delete_memory(
    memory_id: UUID, request: Request, user: CurrentUser, memory: Memory, later: bool = False
) -> Response:
    """``later``: nobody is left to try again (the page is closing), so the worker does it."""
    await limit_writes(request, user)
    try:
        count = await forget_memories(request.app.state.chat, memory, user.id, [memory_id])
    except TurnBusy:
        if later:
            job: Job = {"type": "memory.forget", "user_id": str(user.id), "id": str(memory_id)}
            state = request.app.state
            await enqueue(state.redis, state.keys, Lane.INTERACTIVE, job)
            return Response(status_code=202)
        return JSONResponse(status_code=409, content={"error": "busy"})
    if count == 0:
        raise HTTPException(status_code=404, detail="memory not found")
    return Response(status_code=204)


__all__ = ["router"]
