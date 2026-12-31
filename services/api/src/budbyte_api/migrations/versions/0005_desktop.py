"""Paired PCs, what they are asked to do, and standing permissions. Only adds things.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-31
"""

from __future__ import annotations

from typing import Any

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | None = None
depends_on: str | None = None

_NOW = sa.text("now()")


def _pk() -> sa.Column[Any]:
    return sa.Column(
        "id",
        postgresql.UUID(as_uuid=True),
        primary_key=True,
        server_default=sa.text("gen_random_uuid()"),
    )


def _ref(name: str, target: str, *, primary_key: bool = False) -> sa.Column[Any]:
    return sa.Column(
        name,
        postgresql.UUID(as_uuid=True),
        sa.ForeignKey(target, ondelete="CASCADE"),
        nullable=False,
        primary_key=primary_key,
    )


def _ts(name: str, *, required: bool = False) -> sa.Column[Any]:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=not required)


def _text(name: str) -> sa.Column[Any]:
    return sa.Column(name, sa.Text, nullable=False)


def upgrade() -> None:
    op.create_table(
        "devices",
        _pk(),
        _ref("user_id", "users.id"),
        _text("name"),
        _text("public_key"),
        sa.Column("paused", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column(
            "catalog", postgresql.JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")
        ),
        _ts("paired_at", required=True),
        _ts("last_seen_at"),
        _ts("revoked_at"),
        sa.CheckConstraint("char_length(name) BETWEEN 1 AND 60", name="ck_devices_name_len"),
    )
    op.create_index("ix_devices_user", "devices", ["user_id"])

    op.create_table(
        "desktop_actions",
        _pk(),
        _ref("user_id", "users.id"),
        _ref("device_id", "devices.id"),
        _text("kind"),
        sa.Column("args", postgresql.JSONB, nullable=False),
        _text("summary"),
        _text("detail"),
        _text("reason"),
        sa.Column("tier", sa.Integer, nullable=False),
        sa.Column("status", sa.Text, nullable=False, server_default=sa.text("'pending'")),
        _text("channel"),
        sa.Column("chat_id", sa.BigInteger),
        sa.Column("message_id", sa.BigInteger),
        _ts("requested_at", required=True),
        _ts("expires_at", required=True),
        _ts("decided_at"),
        _ts("sent_at"),
        _ts("finished_at"),
        sa.Column("result_code", sa.Text),
        sa.CheckConstraint("tier BETWEEN 0 AND 2", name="ck_desktop_actions_tier"),
        sa.CheckConstraint("channel IN ('telegram', 'web')", name="ck_desktop_actions_channel"),
        sa.CheckConstraint(
            "status IN ('pending', 'approved', 'sent', 'running', 'done', 'failed', 'unknown', "
            "'denied', 'expired', 'cancelled')",
            name="ck_desktop_actions_status",
        ),
    )
    op.create_index(
        "ix_desktop_actions_user", "desktop_actions", ["user_id", sa.text("requested_at DESC")]
    )
    op.create_index(
        "ix_desktop_actions_open",
        "desktop_actions",
        ["device_id"],
        postgresql_where=sa.text("status IN ('pending', 'approved', 'sent', 'running')"),
    )

    op.create_table(
        "desktop_grants",
        _ref("user_id", "users.id", primary_key=True),
        _ref("device_id", "devices.id", primary_key=True),
        sa.Column("kind", sa.Text, primary_key=True),
        sa.Column("target", sa.Text, primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=_NOW),
    )

    op.add_column("activity", sa.Column("tier", sa.Integer))


def downgrade() -> None:
    op.drop_column("activity", "tier")
    op.drop_table("desktop_grants")
    op.drop_table("desktop_actions")
    op.drop_table("devices")
