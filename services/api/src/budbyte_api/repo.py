"""User-scoped data access. Every function touching a per-user table filters by ``user_id``.

Functions take an ``AsyncSession`` and never commit: the caller (``deps.get_db``) owns the
transaction. They ``flush`` so generated values are visible.
"""

from __future__ import annotations

from datetime import date, datetime
from uuid import UUID, uuid4

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from budbyte_api.models import Identity, ProviderKey, UsageDaily, User
from budbyte_api.models import Session as SessionRow


class IdentityConflict(Exception):  # noqa: N818 (name fixed by the spec)
    """The identity (kind, subject) already belongs to a different user."""


def telegram_display_name(first_name: str | None, username: str | None, tg_id: int) -> str:
    return first_name or username or f"Telegram {tg_id}"


async def get_user(db: AsyncSession, user_id: UUID) -> User | None:
    result = await db.execute(select(User).where(User.id == user_id))
    return result.scalar_one_or_none()


async def lock_timezone(db: AsyncSession, user_id: UUID) -> str:
    """The user's saved zone, held until commit: two tabs saving a new zone at once must not
    both move the same dates."""
    stmt = select(User.timezone).where(User.id == user_id).with_for_update(key_share=True)
    return (await db.execute(stmt)).scalar_one()


async def set_timezone(db: AsyncSession, *, user_id: UUID, timezone: str) -> None:
    """Saving a zone also confirms it: until then times are read as UTC by default."""
    await db.execute(
        update(User).where(User.id == user_id).values(timezone=timezone, timezone_confirmed=True)
    )


async def _user_by_identity(db: AsyncSession, kind: str, subject: str) -> User | None:
    result = await db.execute(
        select(User)
        .join(Identity, Identity.user_id == User.id)
        .where(Identity.kind == kind, Identity.subject == subject)
        .execution_options(populate_existing=True)
    )
    return result.scalar_one_or_none()


async def user_by_telegram(db: AsyncSession, tg_id: int) -> User | None:
    """Lookup only: button presses must never create an account."""
    return await _user_by_identity(db, "telegram", str(tg_id))


async def telegram_chat_id(db: AsyncSession, user_id: UUID) -> int | None:
    """Where to message the user first. A private chat's id is the user's own Telegram id."""
    subject = await db.scalar(
        select(Identity.subject)
        .where(Identity.user_id == user_id, Identity.kind == "telegram")
        .order_by(Identity.created_at, Identity.id)
        .limit(1)
    )
    return int(subject) if subject is not None else None


async def get_or_create_telegram_user(
    db: AsyncSession,
    *,
    tg_id: int,
    username: str | None,
    first_name: str | None,
    is_admin: bool = False,
) -> User:
    """Idempotent and race-safe: the UNIQUE(kind, subject) index decides the winner."""
    subject = str(tg_id)
    existing = await _user_by_identity(db, "telegram", subject)
    if existing is not None:
        return existing

    user_id = uuid4()
    await db.execute(
        pg_insert(User).values(
            id=user_id,
            display_name=telegram_display_name(first_name, username, tg_id),
            is_admin=is_admin,
        )
    )
    claimed = await db.execute(
        pg_insert(Identity)
        .values(user_id=user_id, kind="telegram", subject=subject, username=username)
        .on_conflict_do_nothing(index_elements=[Identity.kind, Identity.subject])
        .returning(Identity.id)
    )
    if claimed.scalar_one_or_none() is None:
        # A concurrent call created this identity first: drop our orphan user, use theirs.
        await db.execute(delete(User).where(User.id == user_id))
        winner = await _user_by_identity(db, "telegram", subject)
        assert winner is not None
        return winner
    user = await _user_by_identity(db, "telegram", subject)
    assert user is not None
    return user


async def list_identities(db: AsyncSession, user_id: UUID) -> list[Identity]:
    result = await db.execute(
        select(Identity)
        .where(Identity.user_id == user_id)
        .order_by(Identity.created_at, Identity.id)
    )
    return list(result.scalars().all())


async def _identity(db: AsyncSession, kind: str, subject: str) -> Identity | None:
    result = await db.execute(
        select(Identity)
        .where(Identity.kind == kind, Identity.subject == subject)
        .execution_options(populate_existing=True)
    )
    return result.scalar_one_or_none()


async def link_identity(
    db: AsyncSession, *, user_id: UUID, kind: str, subject: str, username: str | None
) -> Identity:
    """Attach an identity to ``user_id``. Idempotent for the same user; raises
    ``IdentityConflict`` when another user owns it."""
    await db.execute(
        pg_insert(Identity)
        .values(user_id=user_id, kind=kind, subject=subject, username=username)
        .on_conflict_do_nothing(index_elements=[Identity.kind, Identity.subject])
    )
    identity = await _identity(db, kind, subject)
    assert identity is not None
    if identity.user_id != user_id:
        raise IdentityConflict(f"{kind} identity belongs to another user")
    return identity


async def create_session(
    db: AsyncSession,
    *,
    user_id: UUID,
    token_hash: str,
    expires_at: datetime,
    user_agent: str | None,
    ip: str | None,
) -> SessionRow:
    row = SessionRow(
        user_id=user_id,
        token_hash=token_hash,
        expires_at=expires_at,
        user_agent=user_agent,
        ip=ip,
    )
    db.add(row)
    await db.flush()
    await db.refresh(row)
    return row


async def get_active_session(
    db: AsyncSession, token_hash: str, now: datetime
) -> tuple[SessionRow, User] | None:
    """The session for ``token_hash`` if it is neither revoked nor expired at ``now``."""
    result = await db.execute(
        select(SessionRow, User)
        .join(User, User.id == SessionRow.user_id)
        .where(
            SessionRow.token_hash == token_hash,
            SessionRow.revoked_at.is_(None),
            SessionRow.expires_at > now,
        )
        .execution_options(populate_existing=True)
    )
    row = result.first()
    if row is None:
        return None
    return row[0], row[1]


async def touch_session(db: AsyncSession, token_hash: str, now: datetime) -> None:
    await db.execute(
        update(SessionRow).where(SessionRow.token_hash == token_hash).values(last_seen_at=now)
    )


async def revoke_session(db: AsyncSession, token_hash: str) -> None:
    await db.execute(
        update(SessionRow)
        .where(SessionRow.token_hash == token_hash, SessionRow.revoked_at.is_(None))
        .values(revoked_at=func.now())
    )


async def upsert_provider_key(
    db: AsyncSession, *, user_id: UUID, provider: str, ciphertext: str, last4: str
) -> ProviderKey:
    stmt = pg_insert(ProviderKey).values(
        user_id=user_id, provider=provider, ciphertext=ciphertext, last4=last4
    )
    stmt = stmt.on_conflict_do_update(
        index_elements=[ProviderKey.user_id, ProviderKey.provider],
        set_={
            "ciphertext": stmt.excluded.ciphertext,
            "last4": stmt.excluded.last4,
            "updated_at": func.now(),
        },
    ).returning(ProviderKey.id)
    key_id = (await db.execute(stmt)).scalar_one()
    result = await db.execute(
        select(ProviderKey)
        .where(ProviderKey.id == key_id, ProviderKey.user_id == user_id)
        .execution_options(populate_existing=True)
    )
    return result.scalar_one()


async def list_provider_keys(db: AsyncSession, user_id: UUID) -> list[ProviderKey]:
    result = await db.execute(
        select(ProviderKey).where(ProviderKey.user_id == user_id).order_by(ProviderKey.provider)
    )
    return list(result.scalars().all())


async def delete_provider_key(db: AsyncSession, *, user_id: UUID, provider: str) -> bool:
    result = await db.execute(
        delete(ProviderKey)
        .where(ProviderKey.user_id == user_id, ProviderKey.provider == provider)
        .returning(ProviderKey.id)
    )
    return result.first() is not None


async def add_usage(
    db: AsyncSession,
    *,
    user_id: UUID,
    day: date,
    provider: str,
    model: str,
    prompt_tokens: int,
    completion_tokens: int,
) -> None:
    """Record one call: upsert that increments the day's counters."""
    stmt = pg_insert(UsageDaily).values(
        user_id=user_id,
        day=day,
        provider=provider,
        model=model,
        calls=1,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
    )
    await db.execute(
        stmt.on_conflict_do_update(
            index_elements=[
                UsageDaily.user_id,
                UsageDaily.day,
                UsageDaily.provider,
                UsageDaily.model,
            ],
            set_={
                "calls": UsageDaily.calls + 1,
                "prompt_tokens": UsageDaily.prompt_tokens + stmt.excluded.prompt_tokens,
                "completion_tokens": UsageDaily.completion_tokens + stmt.excluded.completion_tokens,
            },
        )
    )
