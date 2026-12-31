"""PCs API: pairing, the list of PCs, and answering what they were asked to do.

``/device/*`` is for the PC program, which has no session: it proves itself with its key.
``/devices`` and ``/approvals`` are for the signed-in user. Codes, names and keys are never
logged."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, WebSocket
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from budbyte_api.auth.deps import current_user
from budbyte_api.auth.net import client_ip
from budbyte_api.auth.rate import allowed, check_rate
from budbyte_api.db import session_scope
from budbyte_api.deps import Db
from budbyte_api.desktop import pairing, policy, presence, replies, store
from budbyte_api.desktop.service import DecisionStatus, DesktopService
from budbyte_api.models import Device, User
from budbyte_protocol.signing import public_key_from_text, public_key_to_text

START_LIMIT = 10  # per IP
LINE_LIMIT = 60  # connections per IP; a PC that can't connect tries about once a minute
STATUS_LIMIT = 500  # the PC asks every 2 s for up to 10 minutes


def desktop_ready(request: Request) -> None:
    if request.app.state.desktop_key is None:
        raise HTTPException(status_code=503, detail="PC control is not configured")


router = APIRouter(tags=["devices"], dependencies=[Depends(desktop_ready)])


def desktop_user(request: Request, user: Annotated[User, Depends(current_user)]) -> User:
    if not policy.may_use(request.app.state.settings.desktop_access, user):
        raise HTTPException(status_code=403, detail="PC control is not open for this account")
    return user


def desktop_service(request: Request) -> DesktopService:
    state = request.app.state
    if getattr(state, "engine", None) is None:
        raise HTTPException(status_code=503, detail="database not configured")
    return DesktopService(
        session_scope(state.engine),
        state.redis,
        state.keys,
        state.settings.desktop_access,
        lambda: datetime.now(UTC),
    )


DesktopUser = Annotated[User, Depends(desktop_user)]
Service = Annotated[DesktopService, Depends(desktop_service)]


class PairStartIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(max_length=60)
    public_key: str = Field(max_length=64)

    @field_validator("name")
    @classmethod
    def _one_readable_line(cls, value: str) -> str:
        name = " ".join(value.split())
        if not name or not name.isprintable():
            raise ValueError("a PC needs a readable name")
        return name

    @field_validator("public_key")
    @classmethod
    def _a_real_key(cls, value: str) -> str:
        public_key_from_text(value)
        return value


class PairStarted(BaseModel):
    code: str
    number: str  # the PC shows both; the user types the code and picks the number
    expires_at: datetime


class PairStatusIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(max_length=20)
    signature: str = Field(max_length=200)


class PairStatusOut(BaseModel):
    status: pairing.Outcome
    device_id: UUID | None = None
    server_key: str | None = None  # what orders are checked against
    owner: str | None = None


class PairIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(max_length=20)


class PairClaimed(BaseModel):
    name: str
    options: list[str]


class PairConfirmIn(PairIn):
    number: str = Field(max_length=2)


class DeviceOut(BaseModel):
    id: UUID
    name: str
    status: Literal["online", "offline", "paused"]
    last_seen_at: datetime | None
    paired_at: datetime
    always: list[str]  # what runs on it without asking


class DevicePatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    paused: bool


class ApprovalOut(BaseModel):
    id: UUID
    summary: str
    detail: str
    tier: int
    device: str
    reason: str
    requested_at: datetime
    expires_at: datetime


class ApprovalAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    approve: bool
    always: bool = False


class ApprovalResult(BaseModel):
    status: DecisionStatus
    message: str


async def _shown(
    request: Request, db: AsyncSession, user: User, rows: Sequence[Device]
) -> list[DeviceOut]:
    state = request.app.state
    reachable = await presence.online(state.redis, state.keys, [r.id for r in rows])
    grants = await store.always_allowed(db, user.id) if rows else []
    return [
        DeviceOut(
            id=r.id,
            name=r.name,
            status="paused" if r.paused else "online" if r.id in reachable else "offline",
            last_seen_at=r.last_seen_at,
            paired_at=r.paired_at,
            always=[replies.grant_name(g) for g in grants if g.device_id == r.id],
        )
        for r in rows
    ]


@router.post("/device/pair/start", response_model=PairStarted)
async def pair_start(request: Request, body: PairStartIn) -> PairStarted:
    state = request.app.state
    await check_rate(request, "pair_start", client_ip(request, state.settings), START_LIMIT)
    code, number = await pairing.start(
        state.redis, state.keys, name=body.name, public_key=body.public_key
    )
    expires = datetime.now(UTC) + timedelta(seconds=pairing.TTL_SECONDS)
    return PairStarted(code=code, number=number, expires_at=expires)


@router.post("/device/pair/status", response_model=PairStatusOut)
async def pair_status(request: Request, body: PairStatusIn) -> PairStatusOut:
    state = request.app.state
    await check_rate(request, "pair_status", client_ip(request, state.settings), STATUS_LIMIT)
    got = await pairing.collect(state.redis, state.keys, body.code, body.signature)
    if got.status != "done":
        return PairStatusOut(status=got.status)
    server_key = public_key_to_text(state.desktop_key.public_key())
    return PairStatusOut(
        status="done", device_id=got.device_id, server_key=server_key, owner=got.owner
    )


@router.post("/devices/pair", response_model=PairClaimed)
async def pair_claim(request: Request, user: DesktopUser, body: PairIn) -> PairClaimed:
    state = request.app.state
    await check_rate(request, "pair_claim", str(user.id), pairing.CLAIM_LIMIT)
    claim = await pairing.claim(state.redis, state.keys, body.code, user.id)
    if claim is None:
        raise HTTPException(status_code=404, detail="unknown or expired code")
    return PairClaimed(name=claim.name, options=claim.options)


@router.post("/devices/pair/confirm", response_model=DeviceOut)
async def pair_confirm(
    request: Request, user: DesktopUser, service: Service, db: Db, body: PairConfirmIn
) -> DeviceOut:
    row = await service.pair(user, body.code, body.number)
    if row is None:
        raise HTTPException(status_code=409, detail="wrong number or expired code")
    return (await _shown(request, db, user, [row]))[0]


@router.get("/devices", response_model=list[DeviceOut])
async def list_devices(request: Request, user: DesktopUser, db: Db) -> list[DeviceOut]:
    return await _shown(request, db, user, await store.devices(db, user.id))


@router.patch("/devices/{device_id}", response_model=DeviceOut)
async def change_device(
    request: Request,
    user: DesktopUser,
    service: Service,
    db: Db,
    device_id: UUID,
    body: DevicePatch,
) -> DeviceOut:
    row = await service.set_paused(user.id, device_id, body.paused)
    if row is None:
        raise HTTPException(status_code=404, detail="no such PC")
    return (await _shown(request, db, user, [row]))[0]


@router.delete("/devices/{device_id}", status_code=204)
async def remove_device(user: DesktopUser, service: Service, device_id: UUID) -> None:
    if not await service.remove(user.id, device_id):
        raise HTTPException(status_code=404, detail="no such PC")


@router.delete("/devices/{device_id}/always", status_code=204)
async def ask_every_time(user: DesktopUser, service: Service, device_id: UUID) -> None:
    """Take back every "Always allow" on this PC."""
    await service.ask_again(user.id, device_id)


@router.get("/approvals", response_model=list[ApprovalOut])
async def list_approvals(user: DesktopUser, service: Service, db: Db) -> list[ApprovalOut]:
    rows = await store.pending(db, user.id, service.now())
    names = {d.id: d.name for d in await store.devices(db, user.id)} if rows else {}
    return [
        ApprovalOut(
            id=r.id,
            summary=r.summary,
            detail=r.detail,
            tier=r.tier,
            device=names[r.device_id],
            reason=r.reason,
            requested_at=r.requested_at,
            expires_at=r.expires_at,
        )
        for r in rows
        if r.device_id in names
    ]


@router.post("/approvals/{action_id}", response_model=ApprovalResult)
async def answer_approval(
    user: DesktopUser, service: Service, action_id: UUID, body: ApprovalAnswer
) -> ApprovalResult:
    got = await service.decide(
        user.id, action_id, approve=body.approve, always=body.always, via="web"
    )
    if got.status == "gone":
        raise HTTPException(status_code=404, detail="no such request")
    return ApprovalResult(status=got.status, message=got.text)


# Apart from ``router``: its checks need an ordinary request.
line_router = APIRouter(tags=["devices"])


@line_router.websocket("/device/ws")
async def device_line(ws: WebSocket) -> None:
    """The PC program's connection. It proves itself with its key (``desktop.hub``)."""
    state = ws.app.state
    ip = client_ip(ws, state.settings)
    if state.hub is None:
        await _refuse(ws, 1013)
    elif not await allowed(state.redis, state.keys, "device_ws", ip, LINE_LIMIT, window=600):
        await _refuse(ws, 4429)
    else:
        await state.hub.serve(ws)


async def _refuse(ws: WebSocket, code: int) -> None:
    await ws.accept()  # without this the PC would only see a failed connection, not why
    await ws.close(code)


__all__ = ["line_router", "router"]
