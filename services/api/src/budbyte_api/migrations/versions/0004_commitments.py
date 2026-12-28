"""Commitments, nudge settings, activity log, confirmed time zones.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-27
"""

from __future__ import annotations

from typing import Any

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | None = None
depends_on: str | None = None

_UUID_DEFAULT = sa.text("gen_random_uuid()")
_NOW = sa.text("now()")
_CLOCK = "'^([01][0-9]|2[0-3]):[0-5][0-9]$'"


def _pk() -> sa.Column[Any]:
    return sa.Column(
        "id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=_UUID_DEFAULT
    )


def _user_id(*, primary_key: bool = False) -> sa.Column[Any]:
    return sa.Column(
        "user_id",
        postgresql.UUID(as_uuid=True),
        sa.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        primary_key=primary_key,
    )


def _now(name: str) -> sa.Column[Any]:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=False, server_default=_NOW)


def _ts(name: str) -> sa.Column[Any]:
    return sa.Column(name, sa.DateTime(timezone=True))


def _text(name: str, default: str | None = None) -> sa.Column[Any]:
    server_default = sa.text(f"'{default}'") if default is not None else None
    return sa.Column(name, sa.Text, nullable=False, server_default=server_default)


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("timezone_confirmed", sa.Boolean, nullable=False, server_default=sa.false()),
    )
    # A zone other than the default can only have come from the user's browser.
    op.execute("UPDATE users SET timezone_confirmed = true WHERE timezone <> 'UTC'")

    op.create_table(
        "commitments",
        _pk(),
        _user_id(),
        _text("title"),
        sa.Column("context", sa.Text),
        sa.Column("quote", sa.Text),
        _text("source_channel"),
        _text("origin"),
        sa.Column("source_message_id", sa.Text),
        _ts("due_at"),
        _text("due_kind", "none"),
        _text("status", "open"),
        _ts("snoozed_until"),
        _ts("completed_at"),
        sa.Column("recurrence", postgresql.JSONB),
        sa.Column(
            "next_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("commitments.id", ondelete="SET NULL"),
        ),
        _ts("next_nudge_at"),
        _ts("last_nudged_at"),
        sa.Column("nudge_count", sa.Integer, nullable=False, server_default=sa.text("0")),
        _text("dedupe_key"),
        _now("created_at"),
        _now("updated_at"),
        sa.CheckConstraint("char_length(title) BETWEEN 1 AND 200", name="ck_commitments_title_len"),
        sa.CheckConstraint("char_length(quote) <= 300", name="ck_commitments_quote_len"),
        sa.CheckConstraint("char_length(context) <= 300", name="ck_commitments_context_len"),
        sa.CheckConstraint(
            "source_channel IN ('telegram', 'web', 'desktop')", name="ck_commitments_channel"
        ),
        sa.CheckConstraint(
            "origin IN ('explicit', 'passive', 'manual')", name="ck_commitments_origin"
        ),
        sa.CheckConstraint(
            "due_kind IN ('none', 'date', 'datetime')", name="ck_commitments_due_kind"
        ),
        sa.CheckConstraint("(due_kind = 'none') = (due_at IS NULL)", name="ck_commitments_due"),
        sa.CheckConstraint("status IN ('open', 'done', 'snoozed')", name="ck_commitments_status"),
    )
    # Only among unfinished ones: "pay rent" can be added again once it is done.
    op.create_index(
        "uq_commitments_user_dedupe",
        "commitments",
        ["user_id", "dedupe_key"],
        unique=True,
        postgresql_where=sa.text("status <> 'done'"),
    )
    op.create_index(
        "ix_commitments_user_created", "commitments", ["user_id", sa.text("created_at DESC")]
    )
    op.create_index(
        "ix_commitments_next_nudge",
        "commitments",
        ["next_nudge_at"],
        postgresql_where=sa.text("next_nudge_at IS NOT NULL"),
    )
    op.create_index("ix_commitments_next_id", "commitments", ["next_id"])

    op.create_table(
        "nudge_settings",
        _user_id(primary_key=True),
        _text("quiet_start", "22:00"),
        _text("quiet_end", "08:00"),
        _text("tone", "gentle"),
        _text("channel", "telegram"),
        sa.Column("max_per_day", sa.Integer, nullable=False, server_default=sa.text("8")),
        sa.Column("checkin_enabled", sa.Boolean, nullable=False, server_default=sa.true()),
        _text("checkin_time", "08:30"),
        _ts("next_checkin_at"),
        _ts("paused_until"),
        _now("updated_at"),
        sa.CheckConstraint(
            f"quiet_start ~ {_CLOCK} AND quiet_end ~ {_CLOCK} AND checkin_time ~ {_CLOCK}",
            name="ck_nudge_settings_clock",
        ),
        sa.CheckConstraint(
            "tone IN ('gentle', 'direct', 'playful')", name="ck_nudge_settings_tone"
        ),
        sa.CheckConstraint("channel IN ('telegram', 'web')", name="ck_nudge_settings_channel"),
        sa.CheckConstraint("max_per_day BETWEEN 1 AND 30", name="ck_nudge_settings_max"),
    )

    op.create_table(
        "activity",
        _pk(),
        _user_id(),
        _now("at"),
        _text("kind"),
        _text("title"),
        sa.Column("detail", sa.Text),
        _text("channel"),
        sa.Column("outcome", sa.Text),
        sa.Column("ref_id", postgresql.UUID(as_uuid=True)),
        sa.CheckConstraint(
            "kind IN ('memory', 'nudge', 'action', 'approval', 'chat')", name="ck_activity_kind"
        ),
        sa.CheckConstraint("channel IN ('telegram', 'web', 'desktop')", name="ck_activity_channel"),
        sa.CheckConstraint(
            "outcome IN ('done', 'denied', 'expired', 'snoozed', 'ignored')",
            name="ck_activity_outcome",
        ),
    )
    op.create_index("ix_activity_user_at", "activity", ["user_id", sa.text("at DESC")])


def downgrade() -> None:
    op.drop_table("activity")
    op.drop_table("nudge_settings")
    op.drop_table("commitments")
    op.drop_column("users", "timezone_confirmed")
