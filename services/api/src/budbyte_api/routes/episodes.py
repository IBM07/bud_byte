"""Latest "where was I" episode card (spec 4.12)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from budbyte_api.auth.deps import current_user
from budbyte_api.auth.rate import check_rate
from budbyte_api.models import User
from budbyte_api.routes.memory import Memory

router = APIRouter(tags=["episodes"])

CurrentUser = Annotated[User, Depends(current_user)]

EPISODE_SCOPE = "episode"
EPISODE_LIMIT = 20  # per user per minute: a stale card summarises inline with an LLM call
EPISODE_WINDOW = 60


class EpisodeOut(BaseModel):
    id: str
    title: str
    summary: str | None
    open_threads: list[str]
    started_at: str | None
    ended_at: str
    channels: list[str]


@router.get("/episodes/latest", response_model=EpisodeOut | None)
async def latest_episode(request: Request, user: CurrentUser, memory: Memory) -> EpisodeOut | None:
    await check_rate(request, EPISODE_SCOPE, str(user.id), EPISODE_LIMIT, window=EPISODE_WINDOW)
    # May summarise inline on a stale cache (INTERACTIVE lane); that is accepted.
    card = await memory.episodes.where_was_i(user.id, datetime.now(UTC))
    if card is None:
        return None
    return EpisodeOut(
        id=card["id"],
        title=card["title"],
        summary=card["summary"],
        open_threads=card["open_threads"],
        started_at=card.get("started_at"),
        ended_at=card["ended_at"],
        channels=card.get("channels", []),
    )
