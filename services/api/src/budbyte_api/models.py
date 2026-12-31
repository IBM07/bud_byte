"""SQLAlchemy ORM models. Alembic migrations stay hand-written; ``Base.metadata`` lets
alembic compare them. Every per-user table carries ``user_id ... ON DELETE CASCADE``
(enforced by a test)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from budbyte_api.db_types import Vector

_UUID_DEFAULT = text("gen_random_uuid()")


class Base(DeclarativeBase):
    pass


def _uuid_pk() -> Mapped[UUID]:
    return mapped_column(PG_UUID(as_uuid=True), primary_key=True, server_default=_UUID_DEFAULT)


def _user_fk(*, primary_key: bool = False, index: bool = False) -> Mapped[UUID]:
    return mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        primary_key=primary_key,
        index=index,
    )


def _now_col() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class User(Base):
    __tablename__ = "users"

    id: Mapped[UUID] = _uuid_pk()
    display_name: Mapped[str] = mapped_column(Text, nullable=False)
    timezone: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'UTC'"))
    # False until a browser or /timezone set it; until then times are read as UTC.
    timezone_confirmed: Mapped[bool] = mapped_column(nullable=False, server_default=text("false"))
    is_admin: Mapped[bool] = mapped_column(nullable=False, server_default=text("false"))
    created_at: Mapped[datetime] = _now_col()


class Identity(Base):
    __tablename__ = "identities"
    __table_args__ = (
        UniqueConstraint("kind", "subject", name="uq_identities_kind_subject"),
        CheckConstraint("kind IN ('telegram', 'email')", name="ck_identities_kind"),
    )

    id: Mapped[UUID] = _uuid_pk()
    user_id: Mapped[UUID] = _user_fk(index=True)
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    subject: Mapped[str] = mapped_column(Text, nullable=False)
    username: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _now_col()


class Session(Base):
    __tablename__ = "sessions"

    id: Mapped[UUID] = _uuid_pk()
    user_id: Mapped[UUID] = _user_fk(index=True)
    token_hash: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    created_at: Mapped[datetime] = _now_col()
    last_seen_at: Mapped[datetime] = _now_col()
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    user_agent: Mapped[str | None] = mapped_column(Text)
    ip: Mapped[str | None] = mapped_column(Text)


class MagicLink(Base):
    """Pre-auth, so deliberately no ``user_id`` (flag off in Phase 2)."""

    __tablename__ = "magic_links"

    id: Mapped[UUID] = _uuid_pk()
    email: Mapped[str] = mapped_column(Text, nullable=False)
    token_hash: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _now_col()


class ProviderKey(Base):
    __tablename__ = "provider_keys"
    __table_args__ = (
        UniqueConstraint("user_id", "provider", name="uq_provider_keys_user_provider"),
    )

    id: Mapped[UUID] = _uuid_pk()
    user_id: Mapped[UUID] = _user_fk()
    provider: Mapped[str] = mapped_column(Text, nullable=False)
    ciphertext: Mapped[str] = mapped_column(Text, nullable=False)
    last4: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = _now_col()
    updated_at: Mapped[datetime] = _now_col()


class UsageDaily(Base):
    __tablename__ = "usage_daily"

    user_id: Mapped[UUID] = _user_fk(primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    provider: Mapped[str] = mapped_column(Text, primary_key=True)
    model: Mapped[str] = mapped_column(Text, primary_key=True)
    calls: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    prompt_tokens: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default=text("0"))
    completion_tokens: Mapped[int] = mapped_column(
        BigInteger, nullable=False, server_default=text("0")
    )


class Memory(Base):
    """One remembered fact. ``tsv`` (generated, GIN-indexed) is read only in raw SQL, so it
    is deliberately not mapped."""

    __tablename__ = "memories"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('fact', 'preference', 'person', 'place', 'routine')", name="ck_memories_kind"
        ),
        CheckConstraint("char_length(content) BETWEEN 1 AND 500", name="ck_memories_content_len"),
        CheckConstraint(
            "source_channel IN ('telegram', 'web', 'desktop')", name="ck_memories_source_channel"
        ),
        CheckConstraint("trust IN ('trusted', 'untrusted')", name="ck_memories_trust"),
        CheckConstraint("salience BETWEEN 0 AND 1", name="ck_memories_salience"),
        Index(
            "uq_memories_user_hash",
            "user_id",
            "content_hash",
            unique=True,
            postgresql_where=text("superseded_by IS NULL"),
        ),
        Index(
            "ix_memories_user_active",
            "user_id",
            text("created_at DESC"),
            postgresql_where=text("superseded_by IS NULL"),
        ),
    )

    id: Mapped[UUID] = _uuid_pk()
    user_id: Mapped[UUID] = _user_fk()
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str] = mapped_column(Text, nullable=False)
    source_channel: Mapped[str] = mapped_column(Text, nullable=False)
    source_message_id: Mapped[str | None] = mapped_column(Text)
    trust: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'trusted'"))
    embedding: Mapped[list[float] | None] = mapped_column(Vector(384))
    embed_model: Mapped[str | None] = mapped_column(Text)
    salience: Mapped[float] = mapped_column(Float, nullable=False, server_default=text("0.5"))
    pinned: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    recall_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    last_recalled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    superseded_by: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("memories.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = _now_col()
    updated_at: Mapped[datetime] = _now_col()


class Profile(Base):
    __tablename__ = "profiles"
    __table_args__ = (
        CheckConstraint("char_length(markdown) <= 4000", name="ck_profiles_markdown_len"),
    )

    user_id: Mapped[UUID] = _user_fk(primary_key=True)
    markdown: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    updated_at: Mapped[datetime] = _now_col()


class ProfileRevision(Base):
    __tablename__ = "profile_revisions"
    __table_args__ = (
        CheckConstraint("author IN ('you', 'budbyte')", name="ck_profile_revisions_author"),
        CheckConstraint(
            "status IN ('proposed', 'applied', 'dismissed')", name="ck_profile_revisions_status"
        ),
        Index("ix_profile_revisions_user", "user_id", text("created_at DESC")),
        Index(
            "uq_profile_one_proposal",
            "user_id",
            unique=True,
            postgresql_where=text("status = 'proposed'"),
        ),
    )

    id: Mapped[UUID] = _uuid_pk()
    user_id: Mapped[UUID] = _user_fk()
    author: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    before: Mapped[str] = mapped_column(Text, nullable=False)
    after: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = _now_col()
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Episode(Base):
    __tablename__ = "episodes"
    __table_args__ = (
        CheckConstraint("status IN ('open', 'closed')", name="ck_episodes_status"),
        Index("ix_episodes_user_ended", "user_id", text("ended_at DESC")),
        Index(
            "uq_episodes_one_open",
            "user_id",
            unique=True,
            postgresql_where=text("status = 'open'"),
        ),
    )

    id: Mapped[UUID] = _uuid_pk()
    user_id: Mapped[UUID] = _user_fk()
    status: Mapped[str] = mapped_column(Text, nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ended_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    turn_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    channels: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, server_default=text("'{}'")
    )
    last_message_id: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str | None] = mapped_column(Text)
    summary: Mapped[str | None] = mapped_column(Text)
    open_threads: Mapped[list[Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    summarized_for: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _now_col()


class Commitment(Base):
    """A to-do. ``due_at`` is UTC; a date-only one is stored as local midnight."""

    __tablename__ = "commitments"
    __table_args__ = (
        CheckConstraint("char_length(title) BETWEEN 1 AND 200", name="ck_commitments_title_len"),
        CheckConstraint("char_length(quote) <= 300", name="ck_commitments_quote_len"),
        CheckConstraint("char_length(context) <= 300", name="ck_commitments_context_len"),
        CheckConstraint(
            "source_channel IN ('telegram', 'web', 'desktop')", name="ck_commitments_channel"
        ),
        CheckConstraint(
            "origin IN ('explicit', 'passive', 'manual')", name="ck_commitments_origin"
        ),
        CheckConstraint("due_kind IN ('none', 'date', 'datetime')", name="ck_commitments_due_kind"),
        CheckConstraint("(due_kind = 'none') = (due_at IS NULL)", name="ck_commitments_due"),
        CheckConstraint("status IN ('open', 'done', 'snoozed')", name="ck_commitments_status"),
        Index(
            "uq_commitments_user_dedupe",
            "user_id",
            "dedupe_key",
            unique=True,
            postgresql_where=text("status <> 'done'"),
        ),
        Index("ix_commitments_user_created", "user_id", text("created_at DESC")),
        Index(
            "ix_commitments_next_nudge",
            "next_nudge_at",
            postgresql_where=text("next_nudge_at IS NOT NULL"),
        ),
    )

    id: Mapped[UUID] = _uuid_pk()
    user_id: Mapped[UUID] = _user_fk()
    title: Mapped[str] = mapped_column(Text, nullable=False)
    context: Mapped[str | None] = mapped_column(Text)
    quote: Mapped[str | None] = mapped_column(Text)
    source_channel: Mapped[str] = mapped_column(Text, nullable=False)
    origin: Mapped[str] = mapped_column(Text, nullable=False)
    source_message_id: Mapped[str | None] = mapped_column(Text)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    due_kind: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'none'"))
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'open'"))
    snoozed_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    recurrence: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    # The occurrence created when this repeating one was completed (removed again on reopen).
    next_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("commitments.id", ondelete="SET NULL"), index=True
    )
    next_nudge_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_nudged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    nudge_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    dedupe_key: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = _now_col()
    updated_at: Mapped[datetime] = _now_col()


class NudgeSettings(Base):
    __tablename__ = "nudge_settings"
    __table_args__ = (
        CheckConstraint("tone IN ('gentle', 'direct', 'playful')", name="ck_nudge_settings_tone"),
        CheckConstraint("channel IN ('telegram', 'web')", name="ck_nudge_settings_channel"),
        CheckConstraint("max_per_day BETWEEN 1 AND 30", name="ck_nudge_settings_max"),
    )

    user_id: Mapped[UUID] = _user_fk(primary_key=True)
    quiet_start: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'22:00'"))
    quiet_end: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'08:00'"))
    tone: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'gentle'"))
    channel: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'telegram'"))
    max_per_day: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("8"))
    checkin_enabled: Mapped[bool] = mapped_column(nullable=False, server_default=text("true"))
    checkin_time: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'08:30'"))
    next_checkin_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    paused_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = _now_col()


class Activity(Base):
    """What BudByte did, newest first on the Activity screen."""

    __tablename__ = "activity"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('memory', 'nudge', 'action', 'approval', 'chat')", name="ck_activity_kind"
        ),
        CheckConstraint("channel IN ('telegram', 'web', 'desktop')", name="ck_activity_channel"),
        CheckConstraint(
            "outcome IN ('done', 'denied', 'expired', 'snoozed', 'ignored')",
            name="ck_activity_outcome",
        ),
        Index("ix_activity_user_at", "user_id", text("at DESC")),
    )

    id: Mapped[UUID] = _uuid_pk()
    user_id: Mapped[UUID] = _user_fk()
    at: Mapped[datetime] = _now_col()
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    detail: Mapped[str | None] = mapped_column(Text)
    channel: Mapped[str] = mapped_column(Text, nullable=False)
    outcome: Mapped[str | None] = mapped_column(Text)
    ref_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
    tier: Mapped[int | None] = mapped_column(Integer)  # desktop actions only


class Device(Base):
    """A paired PC. ``catalog`` holds the names of what its owner allowed on it."""

    __tablename__ = "devices"
    __table_args__ = (
        CheckConstraint("char_length(name) BETWEEN 1 AND 60", name="ck_devices_name_len"),
        Index("ix_devices_user", "user_id"),
    )

    id: Mapped[UUID] = _uuid_pk()
    user_id: Mapped[UUID] = _user_fk()
    name: Mapped[str] = mapped_column(Text, nullable=False)
    public_key: Mapped[str] = mapped_column(Text, nullable=False)
    paused: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    catalog: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    paired_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class DesktopAction(Base):
    """One request for a PC, from asked to finished. ``desktop.store.move`` changes its status."""

    __tablename__ = "desktop_actions"
    __table_args__ = (
        CheckConstraint("tier BETWEEN 0 AND 2", name="ck_desktop_actions_tier"),
        CheckConstraint("channel IN ('telegram', 'web')", name="ck_desktop_actions_channel"),
        CheckConstraint(
            "status IN ('pending', 'approved', 'sent', 'running', 'done', 'failed', 'unknown', "
            "'denied', 'expired', 'cancelled')",
            name="ck_desktop_actions_status",
        ),
        Index("ix_desktop_actions_user", "user_id", text("requested_at DESC")),
        Index(
            "ix_desktop_actions_open",
            "device_id",
            postgresql_where=text("status IN ('pending', 'approved', 'sent', 'running')"),
        ),
    )

    id: Mapped[UUID] = _uuid_pk()
    user_id: Mapped[UUID] = _user_fk()
    device_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("devices.id", ondelete="CASCADE"), nullable=False
    )
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    args: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    detail: Mapped[str] = mapped_column(Text, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    tier: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'pending'"))
    channel: Mapped[str] = mapped_column(Text, nullable=False)
    chat_id: Mapped[int | None] = mapped_column(BigInteger)
    message_id: Mapped[int | None] = mapped_column(BigInteger)
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    result_code: Mapped[str | None] = mapped_column(Text)


class DesktopGrant(Base):
    """ "Always allow": ``target`` is the app, folder or site, or empty."""

    __tablename__ = "desktop_grants"

    user_id: Mapped[UUID] = _user_fk(primary_key=True)
    device_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("devices.id", ondelete="CASCADE"), primary_key=True
    )
    kind: Mapped[str] = mapped_column(Text, primary_key=True)
    target: Mapped[str] = mapped_column(Text, primary_key=True)
    created_at: Mapped[datetime] = _now_col()
