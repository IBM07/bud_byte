"""Memory: memories (pgvector), profiles, profile revisions, episodes.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-13
"""

from __future__ import annotations

from typing import Any

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from budbyte_api.db_types import Vector

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | None = None
depends_on: str | None = None

_UUID_DEFAULT = sa.text("gen_random_uuid()")
_NOW = sa.text("now()")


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


def _ts(name: str, *, nullable: bool = False) -> sa.Column[Any]:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "memories",
        _pk(),
        _user_id(),
        sa.Column("kind", sa.Text, nullable=False),
        sa.Column("content", sa.Text, nullable=False),
        sa.Column("content_hash", sa.Text, nullable=False),
        sa.Column("source_channel", sa.Text, nullable=False),
        sa.Column("source_message_id", sa.Text),
        sa.Column("trust", sa.Text, nullable=False, server_default=sa.text("'trusted'")),
        sa.Column("embedding", Vector(384)),
        sa.Column("embed_model", sa.Text),
        sa.Column(
            "tsv",
            postgresql.TSVECTOR,
            sa.Computed("to_tsvector('english', content)", persisted=True),
        ),
        sa.Column("salience", sa.REAL, nullable=False, server_default=sa.text("0.5")),
        sa.Column("pinned", sa.Boolean, nullable=False, server_default=sa.text("false")),
        sa.Column("recall_count", sa.Integer, nullable=False, server_default=sa.text("0")),
        _ts("last_recalled_at", nullable=True),
        sa.Column(
            "superseded_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("memories.id", ondelete="SET NULL"),
        ),
        _now("created_at"),
        _now("updated_at"),
        sa.CheckConstraint(
            "kind IN ('fact', 'preference', 'person', 'place', 'routine')", name="ck_memories_kind"
        ),
        sa.CheckConstraint(
            "char_length(content) BETWEEN 1 AND 500", name="ck_memories_content_len"
        ),
        sa.CheckConstraint(
            "source_channel IN ('telegram', 'web', 'desktop')", name="ck_memories_source_channel"
        ),
        sa.CheckConstraint("trust IN ('trusted', 'untrusted')", name="ck_memories_trust"),
        sa.CheckConstraint("salience BETWEEN 0 AND 1", name="ck_memories_salience"),
    )
    op.create_index(
        "uq_memories_user_hash",
        "memories",
        ["user_id", "content_hash"],
        unique=True,
        postgresql_where=sa.text("superseded_by IS NULL"),
    )
    op.create_index(
        "ix_memories_user_active",
        "memories",
        ["user_id", sa.text("created_at DESC")],
        postgresql_where=sa.text("superseded_by IS NULL"),
    )
    op.create_index("ix_memories_tsv", "memories", ["tsv"], postgresql_using="gin")

    op.create_table(
        "profiles",
        _user_id(primary_key=True),
        sa.Column("markdown", sa.Text, nullable=False, server_default=sa.text("''")),
        sa.Column("version", sa.Integer, nullable=False, server_default=sa.text("0")),
        _now("updated_at"),
        sa.CheckConstraint("char_length(markdown) <= 4000", name="ck_profiles_markdown_len"),
    )

    op.create_table(
        "profile_revisions",
        _pk(),
        _user_id(),
        sa.Column("author", sa.Text, nullable=False),
        sa.Column("status", sa.Text, nullable=False),
        sa.Column("reason", sa.Text, nullable=False, server_default=sa.text("''")),
        sa.Column("before", sa.Text, nullable=False),
        sa.Column("after", sa.Text, nullable=False),
        _now("created_at"),
        _ts("decided_at", nullable=True),
        sa.CheckConstraint("author IN ('you', 'budbyte')", name="ck_profile_revisions_author"),
        sa.CheckConstraint(
            "status IN ('proposed', 'applied', 'dismissed')", name="ck_profile_revisions_status"
        ),
    )
    op.create_index(
        "ix_profile_revisions_user",
        "profile_revisions",
        ["user_id", sa.text("created_at DESC")],
    )
    op.create_index(
        "uq_profile_one_proposal",
        "profile_revisions",
        ["user_id"],
        unique=True,
        postgresql_where=sa.text("status = 'proposed'"),
    )

    op.create_table(
        "episodes",
        _pk(),
        _user_id(),
        sa.Column("status", sa.Text, nullable=False),
        _ts("started_at"),
        _ts("ended_at"),
        sa.Column("turn_count", sa.Integer, nullable=False, server_default=sa.text("0")),
        sa.Column(
            "channels", postgresql.ARRAY(sa.Text), nullable=False, server_default=sa.text("'{}'")
        ),
        sa.Column("last_message_id", sa.Text, nullable=False),
        sa.Column("title", sa.Text),
        sa.Column("summary", sa.Text),
        sa.Column(
            "open_threads",
            postgresql.JSONB,
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("summarized_for", sa.Text),
        _now("created_at"),
        sa.CheckConstraint("status IN ('open', 'closed')", name="ck_episodes_status"),
    )
    op.create_index("ix_episodes_user_ended", "episodes", ["user_id", sa.text("ended_at DESC")])
    op.create_index(
        "uq_episodes_one_open",
        "episodes",
        ["user_id"],
        unique=True,
        postgresql_where=sa.text("status = 'open'"),
    )


def downgrade() -> None:
    # The extension stays: other databases/migrations may rely on it.
    op.drop_table("episodes")
    op.drop_table("profile_revisions")
    op.drop_table("profiles")
    op.drop_table("memories")
