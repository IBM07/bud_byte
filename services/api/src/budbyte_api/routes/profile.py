"""Profile API: read, save, apply or dismiss a proposal (spec 4.12). Text is never logged."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from budbyte_api.auth.deps import current_user
from budbyte_api.memory.profile import (
    MAX_MARKDOWN,
    ProfileRevisionRow,
    ProfileView,
    ProposalNotFound,
    StaleProposal,
    VersionConflict,
)
from budbyte_api.models import User
from budbyte_api.routes.memory import Memory, limit_writes

router = APIRouter(tags=["profile"])

CurrentUser = Annotated[User, Depends(current_user)]


class ProposalOut(BaseModel):
    id: UUID
    reason: str
    before: str
    after: str
    created_at: datetime


class RevisionOut(BaseModel):
    id: UUID
    author: str
    status: str
    reason: str
    before: str
    after: str
    created_at: datetime
    decided_at: datetime | None


class ProfileOut(BaseModel):
    markdown: str
    version: int
    updated_at: datetime | None
    proposal: ProposalOut | None
    revisions: list[RevisionOut]


class ProfileIn(BaseModel):
    markdown: str = Field(max_length=MAX_MARKDOWN)
    version: int = Field(ge=0)


def _proposal(r: ProfileRevisionRow) -> ProposalOut:
    return ProposalOut(
        id=r.id, reason=r.reason, before=r.before, after=r.after, created_at=r.created_at
    )


def _revision(r: ProfileRevisionRow) -> RevisionOut:
    return RevisionOut(
        id=r.id,
        author=r.author,
        status=r.status,
        reason=r.reason,
        before=r.before,
        after=r.after,
        created_at=r.created_at,
        decided_at=r.decided_at,
    )


def _out(v: ProfileView) -> ProfileOut:
    return ProfileOut(
        markdown=v.markdown,
        version=v.version,
        updated_at=v.updated_at,
        proposal=_proposal(v.proposal) if v.proposal else None,
        revisions=[_revision(r) for r in v.revisions],
    )


@router.get("/profile", response_model=ProfileOut)
async def get_profile(user: CurrentUser, memory: Memory) -> ProfileOut:
    return _out(await memory.profiles.get(user.id))


@router.put("/profile", response_model=ProfileOut, responses={409: {"model": dict[str, str]}})
async def put_profile(
    body: ProfileIn, request: Request, user: CurrentUser, memory: Memory
) -> ProfileOut | JSONResponse:
    await limit_writes(request, user)
    try:
        saved = await memory.profiles.save(user.id, body.markdown, body.version)
    except VersionConflict:
        return JSONResponse(status_code=409, content={"error": "version_conflict"})
    return _out(saved)


@router.post(
    "/profile/proposals/{revision_id}/apply",
    response_model=ProfileOut,
    responses={409: {"model": dict[str, str]}},
)
async def apply_proposal(
    revision_id: UUID, request: Request, user: CurrentUser, memory: Memory
) -> ProfileOut | JSONResponse:
    await limit_writes(request, user)
    try:
        applied = await memory.profiles.apply(user.id, revision_id)
    except ProposalNotFound:
        raise HTTPException(status_code=404, detail="proposal not found") from None
    except StaleProposal:
        return JSONResponse(status_code=409, content={"error": "stale_proposal"})
    except VersionConflict:
        return JSONResponse(status_code=409, content={"error": "version_conflict"})
    return _out(applied)


@router.post("/profile/proposals/{revision_id}/dismiss", status_code=204, response_class=Response)
async def dismiss_proposal(
    revision_id: UUID, request: Request, user: CurrentUser, memory: Memory
) -> Response:
    await limit_writes(request, user)
    try:
        await memory.profiles.dismiss(user.id, revision_id)
    except ProposalNotFound:
        raise HTTPException(status_code=404, detail="proposal not found") from None
    return Response(status_code=204)
