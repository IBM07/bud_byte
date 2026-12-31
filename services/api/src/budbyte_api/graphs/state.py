"""Graph state and public turn types (spec: "Agent graph")."""

from __future__ import annotations

import operator
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Literal, NotRequired, Required, TypedDict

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


class ForgetAction(TypedDict):
    """A button that forgets one memory; the client confirms it."""

    type: Literal["forget"]
    memory_id: str
    label: str  # the memory's content, truncated for a button


class TodoAction(TypedDict):
    """A to-do this turn added: the client offers Undo and quick edits."""

    type: Literal["todo"]
    commitment_id: str
    label: str  # the title
    due_at: str | None  # ISO 8601
    due_kind: str


class DesktopAction(TypedDict):
    """Something asked of a PC. ``always``: None once it runs, else whether "Always allow" may
    be offered beside Approve and Deny. Telegram only; the web has its Approvals page."""

    type: Literal["desktop"]
    action_id: str
    label: str
    always: bool | None


TurnAction = ForgetAction | TodoAction | DesktopAction


class Turn(TypedDict):
    id: str
    role: Literal["user", "buddy"]
    text: str
    at: str  # ISO 8601
    channel: str
    actions: NotRequired[list[TurnAction]]
    # Set on the user's own words. Missing (forwarded, or older): treat as someone else's.
    trusted: NotRequired[bool]
    # For the "Where was I?" summary: the request before this reply was turned down as not built
    # yet, and the to-dos this reply was about.
    declined: NotRequired[bool]
    todos: NotRequired[list[str]]
    # This reply is about the user's PC: a question that only a button answers, or anything else.
    pc: NotRequired[Literal["asked", "told"]]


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

    mode: Literal[
        "saved", "save_empty", "known", "recall", "forget", "restore", "ambient", "unavailable"
    ]
    known: list[str]  # "known": the stored memory that already says it
    saved: list[str]
    recalled: list[RecalledItem]
    episode: EpisodeCard | None
    profile: str
    actions: list[TurnAction]
    in_profile: bool  # "forget": the profile holds the same words
    # Set for a few turns after a forget request: the buttons a reply may be replaced with.
    offer: list[TurnAction]


class TodoContext(TypedDict, total=False):
    """What the commitments node did this turn. ``lines`` are facts the companion may repeat."""

    mode: Required[Literal["changed", "list", "none", "untrusted", "unavailable"]]
    lines: Required[list[str]]
    actions: list[TodoAction]
    other_facts: bool  # the message also holds something worth remembering
    zone_hint: bool  # a time was used but the user's time zone is only assumed
    titles: list[str]  # every to-do that was added, moved, ticked off or removed
    held: bool  # a reminder will not come at the time asked: code writes the reply


class DesktopContext(TypedDict, total=False):
    """What the desktop node did this turn, with the whole reply."""

    mode: Required[Literal["asked", "started", "told"]]
    text: Required[str]
    actions: list[DesktopAction]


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
    todo: TodoContext | None
    desktop: DesktopContext | None
    save_from: Turn | None  # "yes, save it": the earlier message this one is about
    direct: str | None  # the reply to a question about the app itself, written by code
    forgotten_at: str | None  # ISO 8601: no AI reads the messages up to this moment


def readable(turns: Sequence[Turn], forgotten_at: str | None) -> list[Turn]:
    """The turns an AI may still read. The user keeps seeing all of them."""
    if forgotten_at is None:
        return list(turns)
    since = datetime.fromisoformat(forgotten_at)
    return [t for t in turns if datetime.fromisoformat(t["at"]) > since]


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
    todos_handled: bool = False  # to-dos were read already: ingest must not add them again
    other_facts: bool = False  # ... but the message still holds something to remember


TurnEvent = TurnDelta | TurnDone
