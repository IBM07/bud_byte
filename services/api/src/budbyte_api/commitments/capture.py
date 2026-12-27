"""Adding the promises found in an ordinary message ("I'll call Sam tomorrow")."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Any, Protocol
from uuid import UUID

import structlog
from pydantic import field_validator

from budbyte_api.commitments.due import DueIn, resolve
from budbyte_api.commitments.types import InvalidCommitment, NewCommitment
from budbyte_api.models import Commitment

log = structlog.get_logger()

QUOTE_CHARS = 300


class FoundTodo(DueIn):
    title: str = ""  # lenient like the timing: the extractor drops items without one

    @field_validator("title", mode="before")
    @classmethod
    def _title(cls, value: Any) -> str:
        return value if isinstance(value, str) else ""


class Adder(Protocol):
    async def add(
        self, user_id: UUID, new: NewCommitment, *, tz: str
    ) -> tuple[Commitment, bool]: ...


async def capture(
    todos: Adder,
    user_id: UUID,
    found: Sequence[FoundTodo],
    *,
    text: str,
    channel: str,
    message_id: str | None,
    at: datetime,
    tz: str,
) -> list[Commitment]:
    """Add them; returns the ones this message is responsible for. Safe to run twice: a rerun
    returns the rows it made the first time. ``at`` is when the message was sent, so "in an
    hour" counts from then."""
    added: list[Commitment] = []
    for item in found:
        due = resolve(item, at, tz)
        new = NewCommitment(
            title=item.title,
            source_channel=channel,
            origin="passive",
            due_at=due.at,
            due_kind=due.kind,
            quote=text[:QUOTE_CHARS],
            source_message_id=message_id,
            recurrence=due.rule,
        )
        try:
            row, created = await todos.add(user_id, new, tz=tz)
        except InvalidCommitment:
            log.info("commitments.found_invalid")
            continue
        if created or (message_id is not None and row.source_message_id == message_id):
            added.append(row)
    log.info("commitments.captured", found=len(found), added=len(added))
    return added
