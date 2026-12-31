"""Activity API: what BudByte did, newest first."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict

from budbyte_api.auth.deps import current_user
from budbyte_api.deps import Db
from budbyte_api.memory.store import decode_cursor
from budbyte_api.models import User
from budbyte_api.nudges import activity

router = APIRouter(tags=["activity"])

CurrentUser = Annotated[User, Depends(current_user)]


class ActivityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    at: datetime
    kind: Literal["memory", "nudge", "action", "approval", "chat"]
    title: str
    detail: str | None
    channel: Literal["telegram", "web", "desktop"]
    outcome: Literal["done", "denied", "expired", "snoozed", "ignored"] | None
    tier: int | None = None  # desktop actions only


class ActivityPage(BaseModel):
    items: list[ActivityOut]
    next_cursor: str | None


@router.get("/activity", response_model=ActivityPage)
async def list_activity(
    user: CurrentUser,
    db: Db,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
    cursor: str | None = None,
) -> ActivityPage:
    after = None
    if cursor is not None:
        try:
            after = decode_cursor(cursor)
        except ValueError:
            raise HTTPException(status_code=422, detail="invalid cursor") from None
    rows, following = await activity.page(db, user.id, limit=limit, after=after)
    return ActivityPage(items=[ActivityOut.model_validate(r) for r in rows], next_cursor=following)


__all__ = ["router"]
