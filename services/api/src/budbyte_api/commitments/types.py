"""Commitment value types. No I/O here."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Status = Literal["open", "done", "snoozed"]
DueKind = Literal["none", "date", "datetime"]
Origin = Literal["explicit", "passive", "manual"]
Freq = Literal["daily", "weekdays", "weekly", "monthly"]

CLOCK_PATTERN = r"^([01]\d|2[0-3]):[0-5]\d$"
MAX_TITLE = 200
MAX_TEXT = 300


class RepeatRule(BaseModel):
    """How a commitment repeats, in the user's local time. Stored as JSON."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    freq: Freq
    days: list[int] | None = None  # weekly only; Monday is 0
    day_of_month: int | None = Field(default=None, ge=1, le=31)  # monthly only
    time: str | None = Field(default=None, pattern=CLOCK_PATTERN)  # None: a date-only to-do

    @field_validator("days")
    @classmethod
    def _valid_days(cls, value: list[int] | None) -> list[int] | None:
        if value is None:
            return None
        if any(d < 0 or d > 6 for d in value):
            raise ValueError("days are 0 (Monday) to 6 (Sunday)")
        return sorted(set(value))

    @model_validator(mode="after")
    def _fields_match_freq(self) -> Self:
        if (self.freq == "weekly") != bool(self.days):
            raise ValueError("days are required for weekly, and only for weekly")
        if (self.freq == "monthly") != (self.day_of_month is not None):
            raise ValueError("day_of_month is required for monthly, and only for monthly")
        return self


@dataclass(frozen=True, slots=True)
class NewCommitment:
    title: str
    source_channel: str
    origin: Origin
    due_at: datetime | None = None
    due_kind: DueKind = "none"
    context: str | None = None
    quote: str | None = None
    source_message_id: str | None = None
    recurrence: RepeatRule | None = None


@dataclass(frozen=True, slots=True)
class NudgeEntry:
    """What the due index should hold for one commitment: ``at`` None means nothing."""

    commitment_id: UUID
    at: datetime | None


class InvalidCommitment(ValueError):  # noqa: N818 - reads better as a domain noun
    """The title is empty, or the due date and its kind disagree."""


class DuplicateCommitment(Exception):  # noqa: N818 - reads better as a domain noun
    """Another unfinished commitment already has this title and due time."""
