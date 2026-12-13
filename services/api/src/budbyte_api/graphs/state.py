"""Graph state and public turn types (spec: "Agent graph")."""

from __future__ import annotations

import operator
from dataclasses import dataclass
from typing import Annotated, Literal, TypedDict

from pydantic import BaseModel, Field

from budbyte_api.llm.types import Tier

Intent = Literal[
    "chat",
    "memory_save",
    "memory_recall",
    "commitment",
    "context_restore",
    "desktop_action",
    "help",
]


class Turn(TypedDict):
    id: str
    role: Literal["user", "buddy"]
    text: str
    at: str  # ISO 8601
    channel: str


class EpisodeCard(TypedDict):
    """A "Where was I?" card. ``summary`` is None when the LLM was unavailable."""

    id: str
    title: str
    summary: str | None
    open_threads: list[str]
    ended_at: str  # ISO 8601


class Route(BaseModel):
    intent: Intent
    confidence: float = Field(ge=0.0, le=1.0)


class Incoming(TypedDict):
    id: str
    text: str
    channel: str


class Failure(TypedDict):
    kind: Literal["quota", "providers"]
    tier: Tier
    retry_at: str | None  # ISO 8601


class AgentState(TypedDict, total=False):
    messages: Annotated[list[Turn], operator.add]
    incoming: Incoming | None
    route: Route | None
    tier: Tier
    failure: Failure | None


@dataclass(frozen=True, slots=True)
class TurnDelta:
    text: str


@dataclass(frozen=True, slots=True)
class TurnDone:
    message_id: str
    tier: Tier
    text: str
    memory_saved: bool = False  # the turn already saved the user's memory (ticket 05 sets it)
    user_at: str = ""  # ISO 8601 stamp of the user's turn, for the episode tracker


TurnEvent = TurnDelta | TurnDone
