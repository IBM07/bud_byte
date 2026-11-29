"""Users, identities, sessions, magic links, provider keys, daily usage.

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-29
"""

from __future__ import annotations

from typing import Any

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: str | None = "0001"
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
    op.create_table(
        "users",
        _pk(),
        sa.Column("display_name", sa.Text, nullable=False),
        sa.Column("timezone", sa.Text, nullable=False, server_default=sa.text("'UTC'")),
        sa.Column("is_admin", sa.Boolean, nullable=False, server_default=sa.text("false")),
        _now("created_at"),
    )
    op.create_table(
        "identities",
        _pk(),
        _user_id(),
        sa.Column("kind", sa.Text, nullable=False),
        sa.Column("subject", sa.Text, nullable=False),
        sa.Column("username", sa.Text),
        _now("created_at"),
        sa.UniqueConstraint("kind", "subject", name="uq_identities_kind_subject"),
        sa.CheckConstraint("kind IN ('telegram', 'email')", name="ck_identities_kind"),
    )
    op.create_index("ix_identities_user_id", "identities", ["user_id"])
    op.create_table(
        "sessions",
        _pk(),
        _user_id(),
        sa.Column("token_hash", sa.Text, nullable=False, unique=True),
        _now("created_at"),
        _now("last_seen_at"),
        _ts("expires_at"),
        _ts("revoked_at", nullable=True),
        sa.Column("user_agent", sa.Text),
        sa.Column("ip", sa.Text),
    )
    op.create_index("ix_sessions_user_id", "sessions", ["user_id"])
    op.create_table(
        "magic_links",
        _pk(),
        sa.Column("email", sa.Text, nullable=False),
        sa.Column("token_hash", sa.Text, nullable=False, unique=True),
        _ts("expires_at"),
        _ts("used_at", nullable=True),
        _now("created_at"),
    )
    op.create_table(
        "provider_keys",
        _pk(),
        _user_id(),
        sa.Column("provider", sa.Text, nullable=False),
        sa.Column("ciphertext", sa.Text, nullable=False),
        sa.Column("last4", sa.Text, nullable=False),
        _now("created_at"),
        _now("updated_at"),
        sa.UniqueConstraint("user_id", "provider", name="uq_provider_keys_user_provider"),
    )
    op.create_table(
        "usage_daily",
        _user_id(primary_key=True),
        sa.Column("day", sa.Date, primary_key=True),
        sa.Column("provider", sa.Text, primary_key=True),
        sa.Column("model", sa.Text, primary_key=True),
        sa.Column("calls", sa.Integer, nullable=False, server_default=sa.text("0")),
        sa.Column("prompt_tokens", sa.BigInteger, nullable=False, server_default=sa.text("0")),
        sa.Column("completion_tokens", sa.BigInteger, nullable=False, server_default=sa.text("0")),
    )


def downgrade() -> None:
    op.drop_table("usage_daily")
    op.drop_table("provider_keys")
    op.drop_table("magic_links")
    op.drop_index("ix_sessions_user_id", table_name="sessions")
    op.drop_table("sessions")
    op.drop_index("ix_identities_user_id", table_name="identities")
    op.drop_table("identities")
    op.drop_table("users")
