"""An in-memory ``desktop.store`` with the same rules, for tests without Postgres."""

from __future__ import annotations

from collections.abc import AsyncGenerator, Sequence
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from budbyte_api.desktop import store as real
from budbyte_api.models import DesktopAction, DesktopGrant, Device
from budbyte_protocol.actions import Action, tier_of

NOW = datetime(2026, 12, 31, 9, 0, tzinfo=UTC)
_CHANGES = ("status", "decided_at", "sent_at", "finished_at", "result_code")


class FakeStore:
    """Commits are visible: ``committed`` is False while a transaction is open."""

    ALLOWED = real.ALLOWED
    SEND_WITHIN = real.SEND_WITHIN

    def __init__(self) -> None:
        self.rows: dict[UUID, DesktopAction] = {}
        self.pcs: dict[UUID, Device] = {}
        self.grants: set[tuple[UUID, UUID, str, str]] = set()
        self.log: list[dict[str, Any]] = []  # activity
        self.committed = True

    @asynccontextmanager
    async def scope(self) -> AsyncGenerator[Any]:
        self.committed = False
        before = {i: {k: getattr(r, k) for k in _CHANGES} for i, r in self.rows.items()}
        logged = len(self.log)
        try:
            yield object()
        except BaseException:
            for i, values in before.items():
                for k, v in values.items():
                    setattr(self.rows[i], k, v)
            del self.log[logged:]
            raise
        finally:
            self.committed = True

    async def add_activity(self, _db: Any, user_id: UUID, **kw: Any) -> None:
        self.log.append({"user_id": user_id, **kw})

    def pc(self, user_id: UUID, name: str = "Desk PC", **kw: Any) -> Device:
        base: dict[str, Any] = {
            "id": uuid4(),
            "user_id": user_id,
            "name": name,
            "public_key": "k",
            "paused": False,
            "catalog": {},
            "paired_at": NOW,
        }
        row = Device(**{**base, **kw})
        self.pcs[row.id] = row
        return row

    def _mine(self, user_id: UUID, device_id: UUID) -> Device | None:
        row = self.pcs.get(device_id)
        ok = row is not None and row.user_id == user_id and row.revoked_at is None
        return row if ok else None

    async def add_device(
        self, _db: Any, user_id: UUID, *, name: str, public_key: str, now: datetime
    ) -> Device:
        return self.pc(user_id, name, public_key=public_key, paired_at=now)

    async def devices(self, _db: Any, user_id: UUID) -> list[Device]:
        return [d for d in self.pcs.values() if self._mine(user_id, d.id)]

    async def active_device(self, _db: Any, device_id: UUID) -> Device | None:
        row = self.pcs.get(device_id)
        return row if row is not None and row.revoked_at is None else None

    async def set_paused(
        self, _db: Any, user_id: UUID, device_id: UUID, paused: bool
    ) -> Device | None:
        row = self._mine(user_id, device_id)
        if row is not None:
            row.paused = paused
        return row

    async def seen(
        self,
        _db: Any,
        user_id: UUID,
        device_id: UUID,
        now: datetime,
        catalog: dict[str, Any] | None = None,
    ) -> None:
        row = self._mine(user_id, device_id)
        if row is not None:
            row.last_seen_at = now
            row.catalog = catalog if catalog is not None else row.catalog

    async def revoke(self, _db: Any, user_id: UUID, device_id: UUID, now: datetime) -> bool:
        row = self._mine(user_id, device_id)
        if row is None:
            return False
        row.revoked_at = now
        return True

    async def create(
        self,
        _db: Any,
        user_id: UUID,
        device_id: UUID,
        *,
        action: Action,
        now: datetime,
        chat_id: int | None = None,
        action_id: UUID | None = None,
        **kw: Any,
    ) -> DesktopAction:
        row = DesktopAction(
            id=action_id or uuid4(),
            user_id=user_id,
            device_id=device_id,
            kind=action.kind,
            args=action.model_dump(mode="json"),
            tier=tier_of(action),
            status="pending",
            chat_id=chat_id,
            requested_at=now,
            expires_at=now + real.ASK_FOR,
            **kw,
        )
        self.rows[row.id] = row
        return row

    async def get(self, _db: Any, user_id: UUID, action_id: UUID) -> DesktopAction | None:
        row = self.rows.get(action_id)
        return row if row is not None and row.user_id == user_id else None

    async def move(
        self,
        _db: Any,
        action_id: UUID,
        *,
        user_id: UUID,
        to: real.Status,
        now: datetime,
        result_code: str | None = None,
    ) -> DesktopAction | None:
        row = await self.get(_db, user_id, action_id)
        if row is None or row.status not in real.ALLOWED[to]:
            return None
        if to == "approved" and row.expires_at <= now:
            return None
        if to == "sent" and (not row.decided_at or row.decided_at <= now - real.SEND_WITHIN):
            return None
        row.status = to
        if to in ("approved", "denied"):
            row.decided_at = now
        if to == "sent":
            row.sent_at = now
        if to in real.FINAL:
            row.finished_at = now
        row.result_code = result_code or row.result_code
        return row

    async def set_message(self, _db: Any, action_id: UUID, message_id: int) -> None:
        self.rows[action_id].message_id = message_id

    async def pending(self, _db: Any, user_id: UUID, now: datetime) -> list[DesktopAction]:
        mine = [r for r in self.rows.values() if r.user_id == user_id]
        return [r for r in mine if r.status == "pending" and r.expires_at > now]

    async def sendable(self, _db: Any, device_id: UUID, now: datetime) -> list[DesktopAction]:
        pc = self.pcs[device_id]
        if pc.paused or pc.revoked_at:
            return []
        return [
            r
            for r in self.rows.values()
            if r.device_id == device_id
            and r.status == "approved"
            and r.decided_at
            and r.decided_at > now - real.SEND_WITHIN
        ]

    async def expire_old(self, _db: Any, user_id: UUID, now: datetime) -> Sequence[DesktopAction]:
        closed: list[DesktopAction] = []
        for r in self.rows.values():
            if r.user_id != user_id:
                continue
            asked = r.status == "pending" and r.expires_at <= now
            waited = (
                r.status == "approved" and r.decided_at and r.decided_at <= now - real.SEND_WITHIN
            )
            limit = {"sent": real.START_WITHIN, "running": real.ANSWER_WITHIN}.get(r.status)
            silent = limit and r.sent_at and r.sent_at <= now - limit
            if asked or waited or silent:
                r.result_code = real.NO_ANSWER if r.status == "sent" else None
                r.status = "unknown" if silent else "expired"
                r.finished_at = now
                closed.append(r)
        return closed

    async def deadlines(self, _db: Any, user_id: UUID | None = None) -> dict[UUID, datetime]:
        ends: dict[UUID, datetime] = {}
        for r in self.rows.values():
            if user_id not in (None, r.user_id) or r.status in real.FINAL:
                continue
            at = r.expires_at
            if r.status == "approved" and r.decided_at:
                at = r.decided_at + real.SEND_WITHIN
            elif r.sent_at:
                at = r.sent_at + (real.START_WITHIN if r.status == "sent" else real.ANSWER_WITHIN)
            ends[r.user_id] = min(at, ends.get(r.user_id, at))
        return ends

    async def grant(self, _db: Any, user_id: UUID, device_id: UUID, action: Action) -> None:
        self.grants.add((user_id, device_id, action.kind, real.target_of(action)))

    async def granted(self, _db: Any, user_id: UUID, device_id: UUID, action: Action) -> bool:
        return (user_id, device_id, action.kind, real.target_of(action)) in self.grants

    async def always_allowed(self, _db: Any, user_id: UUID) -> list[DesktopGrant]:
        mine = [g for g in sorted(self.grants, key=str) if g[0] == user_id]
        return [DesktopGrant(user_id=u, device_id=d, kind=k, target=t) for u, d, k, t in mine]

    async def ungrant(self, _db: Any, user_id: UUID, device_id: UUID) -> None:
        self.grants = {g for g in self.grants if g[:2] != (user_id, device_id)}
