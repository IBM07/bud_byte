"""Graph state and public turn types (spec: "Agent graph")."""

from __future__ import annotations

import operator
from dataclasses import dataclass
from typing import Annotated, Literal, NotRequired, TypedDict

from pydantic import BaseModel, Field

from budbyte_api.llm.types import Tier

Intent = Literal[
    "chat",
    "memory_save",
    "memory_recall",
    "commitment",
    "context_restore",
    "memory_forget",
    "desktop_action",
    "help",
]


class TurnAction(TypedDict):
    """A button the buddy offers under a reply. Only "forget" exists; the client confirms it."""

    type: Literal["forget"]
    memory_id: str
    label: str  # the memory's content, truncated for a button


class Turn(TypedDict):
    id: str
    role: Literal["user", "buddy"]
    text: str
    at: str  # ISO 8601
    channel: str
    actions: NotRequired[list[TurnAction]]


class EpisodeCard(TypedDict):
    """A "Where was I?" card. ``summary`` is None when the LLM was unavailable."""

    id: str
    title: str
    summary: str | None
    open_threads: list[str]
    ended_at: str  # ISO 8601
    started_at: NotRequired[str]  # ISO 8601; set by the tracker, absent on hand-built cards
    channels: NotRequired[list[str]]


class RecalledItem(TypedDict):
    id: str
    kind: str
    content: str
    trust: str
    when: str  # "3 Mar" style label


class MemoryContext(TypedDict, total=False):
    """What the memory node hands the companion for one turn. TypedDict, not pydantic, so the
    checkpoint serializer needs no allow-list entry."""

    mode: Literal["saved", "save_empty", "recall", "forget", "restore", "ambient", "unavailable"]
    saved: list[str]
    recalled: list[RecalledItem]
    episode: EpisodeCard | None
    profile: str
    actions: list[TurnAction]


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
    memory: MemoryContext | None


@dataclass(frozen=True, slots=True)
class TurnDelta:
    text: str


@dataclass(frozen=True, slots=True)
class TurnDone:
    message_id: str
    tier: Tier
    text: str
    memory_saved: bool = False  # the turn already saved the user's memory (skips ingest extract)
    user_at: str = ""  # ISO 8601 stamp of the user's turn, for the episode tracker
    actions: tuple[TurnAction, ...] = ()
    memory_mode: str | None = None  # the memory node's mode this turn ("forget" skips ingest)


TurnEvent = TurnDelta | TurnDone
