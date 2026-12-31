"""Everything BudByte keeps about one user, as a zip: a text to read, and JSON for programs.

Built in memory and sent straight to the user; nothing is stored. Left out on purpose: AI keys,
session tokens, and columns that only make sense to the app (hashes, embeddings)."""

from __future__ import annotations

import io
import json
import zipfile
from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime
from typing import TYPE_CHECKING, Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from budbyte_api.models import (
    Activity,
    Base,
    Commitment,
    DesktopAction,
    DesktopGrant,
    Device,
    Episode,
    Identity,
    Memory,
    NudgeSettings,
    Profile,
    ProfileRevision,
    ProviderKey,
    Session,
    UsageDaily,
    User,
)
from budbyte_api.timezones import zone_of

if TYPE_CHECKING:
    from budbyte_api.chat.service import ChatService
    from budbyte_api.graphs.state import Turn

EXPORT_LIMIT = 5  # per user per window: each one reads everything
EXPORT_WINDOW = 3600
EXPORT_SCOPE = "export"

# One file per kind of data: (name inside the file, table). A test fails when a table with a
# user's data is missing here.
FILES: dict[str, tuple[tuple[str, type[Base]], ...]] = {
    "memories.json": (("memories", Memory),),
    "to-dos.json": (("to_dos", Commitment),),
    "profile.json": (("profile", Profile), ("changes", ProfileRevision)),
    "chat-summaries.json": (("summaries", Episode),),
    "activity.json": (("activity", Activity),),
    "computers.json": (
        ("computers", Device),
        ("actions", DesktopAction),
        ("always_allowed", DesktopGrant),
    ),
    "settings.json": (
        ("account", User),
        ("sign_in_methods", Identity),
        ("nudges", NudgeSettings),
        ("saved_ai_keys", ProviderKey),
        ("signed_in_browsers", Session),
        ("ai_usage", UsageDaily),
    ),
}
HIDDEN_COLUMNS = frozenset(
    {
        "user_id",
        "ciphertext",
        "last4",
        "token_hash",
        "content_hash",
        "dedupe_key",
        "embedding",
        "embed_model",
        "public_key",
        "chat_id",
        "message_id",
    }
)

Rows = list[dict[str, Any]]


def file_name(now: datetime) -> str:
    return f"budbyte-export-{now:%Y-%m-%d}.zip"


def _plain(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.astimezone(UTC).isoformat()
    if isinstance(value, date | UUID):
        return str(value)
    return value


async def _rows(db: AsyncSession, model: type[Base], user_id: UUID) -> Rows:
    table = model.__table__
    columns = [c for c in table.columns if c.name not in HIDDEN_COLUMNS]
    owner = table.c.id if model is User else table.c.user_id
    order = [
        c
        for c in table.columns
        if c.name in ("created_at", "at", "day", "requested_at", "paired_at")
    ]
    result = await db.execute(select(*columns).where(owner == user_id).order_by(*order))
    return [{key: _plain(value) for key, value in row.items()} for row in result.mappings()]


async def build_export(db: AsyncSession, chat: ChatService, user: User, now: datetime) -> bytes:
    files: dict[str, dict[str, Rows]] = {}
    for name, parts in FILES.items():
        files[name] = {key: await _rows(db, model, user.id) for key, model in parts}
    turns = await chat.whole_history(str(user.id))
    return pack(files, turns, tz=user.timezone, now=now)


def pack(
    files: Mapping[str, Mapping[str, Rows]], turns: Sequence[Turn], *, tz: str, now: datetime
) -> bytes:
    messages = [
        {"at": t["at"], "from": t["role"], "channel": t["channel"], "text": t["text"]}
        for t in turns
    ]
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("read-me-first.md", readable_text(files, turns, tz=tz, now=now))
        for name, content in {**files, "chat.json": {"messages": messages}}.items():
            z.writestr(name, json.dumps(content, ensure_ascii=False, indent=2))
    return out.getvalue()


def _when(value: str | None, tz: str) -> str:
    if not value:
        return ""
    at = datetime.fromisoformat(value).astimezone(zone_of(tz))
    return f"{at.day} {at:%b %Y, %H:%M}"


def _line(text: Any) -> str:
    return " ".join(str(text or "").split())


def readable_text(
    files: Mapping[str, Mapping[str, Rows]], turns: Sequence[Turn], *, tz: str, now: datetime
) -> str:
    """The part meant for people. The JSON files hold every detail."""
    out = [
        "# Your BudByte data",
        "",
        f"Made on {_when(now.isoformat(), tz)} ({tz}). The other files in this zip hold the same "
        "data in full, for programs. AI keys and sign-in tokens are left out on purpose.",
        "",
        "## Profile",
        "",
        *(
            [row["markdown"] or "(empty)" for row in files["profile.json"]["profile"]]
            or ["(empty)"]
        ),
        "",
        "## Memories",
        "",
    ]
    memories = [m for m in files["memories.json"]["memories"] if m["superseded_by"] is None]
    out += [f"- {_line(m['content'])} ({_when(m['created_at'], tz)})" for m in memories]
    out += ["", "## To-dos", ""]
    for row in files["to-dos.json"]["to_dos"]:
        box = "x" if row["status"] == "done" else " "
        due = f" (due {_when(row['due_at'], tz)})" if row["due_at"] else ""
        out.append(f"- [{box}] {_line(row['title'])}{due}")
    out += ["", "## Chat summaries", ""]
    out += [
        f"- {_when(s['ended_at'], tz)}: {_line(s['title'])}. {_line(s['summary'])}"
        for s in files["chat-summaries.json"]["summaries"]
        if s["summary"]
    ]
    out += ["", "## Chat", ""]
    for t in turns:
        who = "You" if t["role"] == "user" else "BudByte"
        out += [f"**{who}**, {_when(t['at'], tz)} ({t['channel']})", "", t["text"], ""]
    return "\n".join(out)
