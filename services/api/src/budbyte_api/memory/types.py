"""Plain data types shared by the memory modules. Frozen so callers can not mutate rows."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Literal
from uuid import UUID

if TYPE_CHECKING:
    from budbyte_api.commitments.capture import FoundTodo

Kind = Literal["fact", "preference", "person", "place", "routine"]
Trust = Literal["trusted", "untrusted"]
Channel = Literal["telegram", "web", "desktop"]
# "skipped": an untrusted save that would touch a trusted row; nothing was stored or changed.
Action = Literal["inserted", "reinforced", "superseded", "skipped"]
OnTodos = Callable[[Sequence["FoundTodo"]], Awaitable[None]]


@dataclass(frozen=True, slots=True)
class NewMemory:
    kind: Kind
    content: str
    salience: float
    trust: Trust
    source_channel: Channel
    source_message_id: str | None = None
    supersedes: UUID | None = None


@dataclass(frozen=True, slots=True)
class StoreOutcome:
    id: UUID
    action: Action


@dataclass(frozen=True, slots=True)
class Recalled:
    """One search hit. ``cos`` is None for keyword-only hits."""

    id: UUID
    kind: str
    content: str
    trust: str
    source_channel: str
    pinned: bool
    created_at: datetime
    last_recalled_at: datetime | None
    strength: float
    score: float
    cos: float | None


@dataclass(frozen=True, slots=True)
class MemoryView:
    """A memory as the Memory screen and manual edits see it."""

    id: UUID
    kind: str
    content: str
    trust: str
    source_channel: str
    pinned: bool
    salience: float
    recall_count: int
    created_at: datetime
    last_recalled_at: datetime | None
    strength: float
    embedded: bool


class DuplicateMemory(Exception):  # noqa: N818 - reads better as a domain noun
    """An edit would make this memory identical to another active one."""
