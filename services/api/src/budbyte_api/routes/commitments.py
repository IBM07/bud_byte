"""To-dos API: list, add, edit, complete, snooze, delete. Titles are never logged."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated, Any, Literal, Self
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator

from budbyte_api.auth.deps import current_user
from budbyte_api.auth.rate import check_rate
from budbyte_api.commitments.recurrence import local_start
from budbyte_api.commitments.service import CommitmentService
from budbyte_api.commitments.types import (
    MAX_TEXT,
    MAX_TITLE,
    DueKind,
    DuplicateCommitment,
    InvalidCommitment,
    NewCommitment,
    RepeatRule,
    Status,
)
from budbyte_api.db import session_scope
from budbyte_api.memory.store import decode_cursor
from budbyte_api.models import Commitment, User
from budbyte_api.timezones import zone_of

router = APIRouter(tags=["commitments"])

TODO_WRITE_LIMIT = 60  # per user per window
TODO_WRITE_WINDOW = 60

CurrentUser = Annotated[User, Depends(current_user)]


class CommitmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    context: str | None
    due_at: datetime | None
    due_kind: DueKind
    status: Status
    snoozed_until: datetime | None
    recurrence: RepeatRule | None
    source_channel: str
    quote: str | None
    created_at: datetime
    completed_at: datetime | None


class CommitmentPatched(CommitmentOut):
    following: CommitmentOut | None = None  # the next one, when a repeating to-do was completed


class CommitmentPage(BaseModel):
    items: list[CommitmentOut]
    next_cursor: str | None


class CommitmentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=MAX_TITLE)
    context: str | None = Field(default=None, max_length=MAX_TEXT)
    due_at: AwareDatetime | None = None
    due_kind: DueKind = "none"
    recurrence: RepeatRule | None = None


class CommitmentPatch(BaseModel):
    """Either an edit (title, context, due date, repeat), or ``status``, or ``snoozed_until``."""

    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=MAX_TITLE)
    context: str | None = Field(default=None, max_length=MAX_TEXT)
    due_at: AwareDatetime | None = None
    due_kind: DueKind | None = None
    recurrence: RepeatRule | None = None
    status: Literal["open", "done"] | None = None
    snoozed_until: AwareDatetime | None = None

    @field_validator("title", "due_kind", "status", "snoozed_until", mode="before")
    @classmethod
    def _no_explicit_null(cls, value: object) -> object:
        if value is None:
            raise ValueError("must not be null")
        return value

    @model_validator(mode="after")
    def _one_kind_of_change(self) -> Self:
        sent = self.model_fields_set
        if not sent:
            raise ValueError("send at least one change")
        if len(sent) > 1 and sent & {"status", "snoozed_until"}:
            raise ValueError("status and snoozed_until are changed on their own")
        if ("due_at" in sent) != ("due_kind" in sent):
            raise ValueError("due_at and due_kind go together")
        return self


def commitment_service(request: Request) -> CommitmentService:
    state = request.app.state
    if getattr(state, "engine", None) is None:
        raise HTTPException(status_code=503, detail="database not configured")
    return CommitmentService(
        session_scope(state.engine), state.redis, state.keys, lambda: datetime.now(UTC)
    )


Todos = Annotated[CommitmentService, Depends(commitment_service)]


async def limit_todo_writes(request: Request, user: User) -> None:
    await check_rate(request, "todowrite", str(user.id), TODO_WRITE_LIMIT, window=TODO_WRITE_WINDOW)


def _due(due_at: datetime | None, due_kind: str | None, tz: str) -> datetime | None:
    """A date-only due date is stored as midnight in the user's own time zone."""
    if due_at is None or due_kind != "date":
        return due_at
    return local_start(due_at.astimezone(zone_of(tz)).date(), tz)


@router.get("/commitments", response_model=CommitmentPage)
async def list_commitments(
    user: CurrentUser,
    todos: Todos,
    status: Literal["active", "done"] = "active",
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
    cursor: str | None = None,
) -> CommitmentPage:
    """``active`` (open and snoozed) newest first, or ``done`` latest finished first."""
    after = None
    if cursor is not None:
        try:
            after = decode_cursor(cursor)
        except ValueError:
            raise HTTPException(status_code=422, detail="invalid cursor") from None
    rows, following = await todos.page(user.id, done=status == "done", limit=limit, after=after)
    return CommitmentPage(
        items=[CommitmentOut.model_validate(r) for r in rows], next_cursor=following
    )


@router.post("/commitments", status_code=201, response_model=CommitmentOut)
async def create_commitment(
    body: CommitmentIn, request: Request, response: Response, user: CurrentUser, todos: Todos
) -> CommitmentOut:
    """201 when added, 200 with the existing one when it is already on the list."""
    await limit_todo_writes(request, user)
    new = NewCommitment(
        title=body.title,
        context=body.context,
        due_at=_due(body.due_at, body.due_kind, user.timezone),
        due_kind=body.due_kind,
        recurrence=body.recurrence,
        source_channel="web",
        origin="manual",
    )
    try:
        row, created = await todos.add(user.id, new, tz=user.timezone)
    except InvalidCommitment as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    if not created:
        response.status_code = 200
    return CommitmentOut.model_validate(row)


@router.patch(
    "/commitments/{commitment_id}",
    response_model=CommitmentPatched,
    responses={409: {"model": dict[str, str]}},
)
async def patch_commitment(
    commitment_id: UUID, body: CommitmentPatch, request: Request, user: CurrentUser, todos: Todos
) -> CommitmentPatched | JSONResponse:
    await limit_todo_writes(request, user)
    following: Commitment | None = None
    try:
        if body.status == "done":
            done = await todos.complete(user.id, commitment_id, tz=user.timezone)
            row, following = done if done is not None else (None, None)
        elif body.status == "open":
            row = await todos.reopen(user.id, commitment_id)
        elif body.snoozed_until is not None:
            if body.snoozed_until <= todos.now():
                raise HTTPException(status_code=422, detail="snoozed_until is in the past")
            row = await todos.snooze(user.id, commitment_id, body.snoozed_until)
        else:
            changes: dict[str, Any] = {n: getattr(body, n) for n in body.model_fields_set}
            if "due_at" in changes:
                changes["due_at"] = _due(body.due_at, body.due_kind, user.timezone)
            row = await todos.update(user.id, commitment_id, changes, tz=user.timezone)
    except DuplicateCommitment:
        return JSONResponse(status_code=409, content={"error": "duplicate"})
    except InvalidCommitment as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    if row is None:
        raise HTTPException(status_code=404, detail="to-do not found")
    out = CommitmentPatched.model_validate(row)
    if following is not None:
        out.following = CommitmentOut.model_validate(following)
    return out


@router.delete("/commitments/{commitment_id}", status_code=204, response_class=Response)
async def delete_commitment(
    commitment_id: UUID, request: Request, user: CurrentUser, todos: Todos
) -> Response:
    await limit_todo_writes(request, user)
    if not await todos.remove(user.id, commitment_id):
        raise HTTPException(status_code=404, detail="to-do not found")
    return Response(status_code=204)


__all__ = ["router"]
