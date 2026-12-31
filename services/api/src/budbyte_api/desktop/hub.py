"""The lines to connected PCs (ADR 0011).

A PC dials in, proves its key, and stays connected. Postgres says what it should do; a wake on
Redis only says "look again". An order is marked sent, and that is committed, before it leaves,
so a crash can lose an order but never send it twice. Nothing a PC says is logged."""

from __future__ import annotations

import asyncio
import contextlib
import json
import secrets
import time
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID

import structlog
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi import WebSocket, WebSocketDisconnect
from pydantic import BaseModel, ValidationError
from redis.exceptions import RedisError
from sqlalchemy.ext.asyncio import AsyncSession

from budbyte_api.desktop import presence, replies, store, tell
from budbyte_api.models import DesktopAction, Device
from budbyte_api.nudges import activity
from budbyte_api.redis_keys import RedisKeys
from budbyte_protocol.actions import parse_action
from budbyte_protocol.messages import (
    MAX_MESSAGE_BYTES,
    PROTOCOL_VERSION,
    Catalog,
    Challenge,
    FromDevice,
    Hello,
    OrderMessage,
    Paused,
    Progress,
    Proof,
    Result,
    parse_from_device,
)
from budbyte_protocol.signing import (
    Order,
    challenge_text,
    proves,
    public_key_from_text,
    sign_order,
)

log = structlog.get_logger()

HANDSHAKE_SECONDS = 10.0
SUBSCRIPTION_CHECK_SECONDS = 60.0
RESUBSCRIBE_SECONDS = 1.0

BAD_MESSAGE = 4400
BAD_PROOF = 4401
REMOVED = 4403  # the PC stops for good
TOO_SLOW = 4408
REPLACED = 4409
OLD_VERSION = 4426
TOO_BIG = 1009
RESTARTING = 1012

SessionScope = Callable[[], AbstractAsyncContextManager[AsyncSession]]


class _CloseLine(Exception):  # noqa: N818 - a way out, not an error
    def __init__(self, code: int) -> None:
        super().__init__(code)
        self.code = code


@dataclass(slots=True, eq=False)
class _Line:
    ws: WebSocket
    device_id: UUID
    user_id: UUID
    name: str
    token: str = field(default_factory=lambda: secrets.token_hex(8))
    look: asyncio.Event = field(default_factory=asyncio.Event)
    ended: asyncio.Future[int] = field(
        default_factory=lambda: asyncio.get_running_loop().create_future()
    )
    paused: bool = False  # what the PC was last told, or said itself

    async def send(self, message: BaseModel) -> None:
        await self.ws.send_text(message.model_dump_json())

    def end(self, code: int) -> None:
        if not self.ended.done():
            self.ended.set_result(code)


async def _receive(ws: WebSocket) -> FromDevice:
    message = await ws.receive()
    if message["type"] == "websocket.disconnect":
        raise WebSocketDisconnect(message.get("code") or 1006)
    text = message.get("text")
    if text is None:
        raise _CloseLine(BAD_MESSAGE)
    if len(text.encode()) > MAX_MESSAGE_BYTES:
        raise _CloseLine(TOO_BIG)
    try:
        return parse_from_device(text)
    except ValidationError:
        raise _CloseLine(BAD_MESSAGE) from None  # the error would quote what was said


async def _receive_soon(ws: WebSocket) -> FromDevice:
    """While connecting. Only the PC is timed, not our database: that may have to wake up first."""
    try:
        async with asyncio.timeout(HANDSHAKE_SECONDS):
            return await _receive(ws)
    except TimeoutError:
        raise _CloseLine(TOO_SLOW) from None


class Hub:
    def __init__(
        self,
        scope: SessionScope,
        redis: Any,
        keys: RedisKeys,
        signing_key: Ed25519PrivateKey,
        *,
        now: Callable[[], datetime],
    ) -> None:
        self._scope = scope
        self._redis = redis
        self._keys = keys
        self._signing_key = signing_key
        self._now = now
        self._lines: dict[UUID, _Line] = {}
        self._needed = asyncio.Event()
        self._listener: asyncio.Task[None] | None = None

    def start(self) -> None:
        self._listener = asyncio.create_task(self._listen())

    async def stop(self) -> None:
        """Send every PC away; it dials again and finds the next server."""
        for line in list(self._lines.values()):
            line.end(RESTARTING)
        if self._listener is not None:
            self._listener.cancel()
            await asyncio.wait({self._listener})

    # --- wakes ---

    async def _listen(self) -> None:
        """One subscription per process, from the first PC on. Never ends by itself."""
        await self._needed.wait()
        while True:
            try:
                async with self._redis.pubsub() as channel:
                    await channel.subscribe(self._keys.device_wake())
                    for line in self._lines.values():  # what was said while nobody listened
                        line.look.set()
                    await self._pass_on(channel)
            except (RedisError, OSError) as exc:
                log.warning("desktop.subscription_lost", error=type(exc).__name__)
                await asyncio.sleep(RESUBSCRIBE_SECONDS)

    async def _pass_on(self, channel: Any) -> None:
        checked = time.monotonic()
        while True:
            message = await channel.get_message(
                ignore_subscribe_messages=True, timeout=SUBSCRIPTION_CHECK_SECONDS
            )
            if time.monotonic() - checked >= SUBSCRIPTION_CHECK_SECONDS:
                await channel.ping()  # a dead connection shows itself only when it is used
                checked = time.monotonic()
            # None is not always a full wait: the client also returns it for an acknowledgement.
            if message is None or message["type"] != "message":
                continue
            with contextlib.suppress(ValueError):
                line = self._lines.get(UUID(str(message["data"])))
                if line is not None:
                    line.look.set()

    # --- one line ---

    async def serve(self, ws: WebSocket) -> None:
        await ws.accept()
        try:
            line = await self._greet(ws)
            code = await self._keep(line)
        except _CloseLine as way_out:
            code = way_out.code
        except WebSocketDisconnect:
            return
        log.info("desktop.line_closed", code=code)
        with contextlib.suppress(RuntimeError, WebSocketDisconnect):  # it may be gone already
            await ws.close(code)

    async def _greet(self, ws: WebSocket) -> _Line:
        hello = await _receive_soon(ws)
        if not isinstance(hello, Hello):
            raise _CloseLine(BAD_MESSAGE)
        if hello.protocol != PROTOCOL_VERSION:
            raise _CloseLine(OLD_VERSION)
        nonce = secrets.token_urlsafe(32)
        await ws.send_text(Challenge(nonce=nonce, at=self._now()).model_dump_json())
        proof = await _receive_soon(ws)
        if not isinstance(proof, Proof):
            raise _CloseLine(BAD_MESSAGE)
        async with self._scope() as db:
            device = await store.active_device(db, hello.device_id)
        if device is None:
            raise _CloseLine(REMOVED)
        key = public_key_from_text(device.public_key)
        if not proves(key, challenge_text(device.id, nonce), proof.signature):
            raise _CloseLine(BAD_PROOF)
        line = _Line(ws, device.id, device.user_id, device.name)
        while True:  # first what happened while it was away; its lists mean "ready"
            message = await _receive_soon(ws)
            await self._hear(line, message)
            if isinstance(message, Catalog):
                return line

    async def _keep(self, line: _Line) -> int:
        """Until the line ends. Returns the code to close it with."""
        old = self._lines.get(line.device_id)
        self._lines[line.device_id] = line
        if old is not None:
            old.end(REPLACED)
        self._needed.set()
        line.look.set()
        log.info("desktop.connected")
        jobs = [
            asyncio.ensure_future(job)
            for job in (self._read(line), self._write(line), self._stay_online(line))
        ]
        try:
            await asyncio.wait({line.ended, *jobs}, return_when=asyncio.FIRST_COMPLETED)
            if line.ended.done():
                return line.ended.result()
            for job in jobs:
                if job.done():
                    job.result()  # raises why it ended
            return RESTARTING
        finally:
            for job in jobs:
                job.cancel()
            await asyncio.gather(*jobs, return_exceptions=True)
            await self._goodbye(line)

    async def _goodbye(self, line: _Line) -> None:
        if self._lines.get(line.device_id) is line:
            del self._lines[line.device_id]
        try:
            await presence.set_offline(self._redis, self._keys, line.device_id, line=line.token)
            async with self._scope() as db:
                await store.seen(db, line.user_id, line.device_id, self._now())
        except Exception as exc:  # the line is over either way
            log.warning("desktop.goodbye_failed", error=type(exc).__name__)

    async def _stay_online(self, line: _Line) -> None:
        while True:
            await presence.set_online(self._redis, self._keys, line.device_id, line=line.token)
            await asyncio.sleep(presence.REFRESH_SECONDS)

    async def _read(self, line: _Line) -> None:
        while True:
            await self._hear(line, await _receive(line.ws))

    async def _write(self, line: _Line) -> None:
        while True:
            await line.look.wait()
            line.look.clear()
            await self._look(line)

    async def _look(self, line: _Line) -> None:
        """Bring the PC up to date with Postgres."""
        async with self._scope() as db:
            device = await store.active_device(db, line.device_id)
            waiting = await store.sendable(db, line.device_id, self._now()) if device else []
        if device is None:
            raise _CloseLine(REMOVED)
        await self._pass_pause(line, device)
        for row in waiting:
            now = self._now()
            async with self._scope() as db:
                sent = await store.move(db, row.id, user_id=line.user_id, to="sent", now=now)
            if sent is not None:
                await line.send(self._order(sent, now))

    @staticmethod
    async def _pass_pause(line: _Line, device: Device) -> None:
        if device.paused != line.paused:
            line.paused = device.paused
            await line.send(Paused(paused=device.paused))

    def _order(self, row: DesktopAction, now: datetime) -> OrderMessage:
        assert row.decided_at is not None
        order = Order(
            id=row.id,
            device_id=row.device_id,
            action=parse_action(row.args),
            issued_at=now,
            expires_at=row.decided_at + store.SEND_WITHIN,
        )
        return OrderMessage(order=sign_order(self._signing_key, order))

    # --- what the PC says ---

    async def _hear(self, line: _Line, message: FromDevice) -> None:
        match message:
            case Catalog():
                async with self._scope() as db:
                    catalog = json.loads(message.model_dump_json(exclude={"type"}))
                    await store.seen(db, line.user_id, line.device_id, self._now(), catalog)
            case Paused():
                line.paused = message.paused
                async with self._scope() as db:
                    await store.set_paused(db, line.user_id, line.device_id, message.paused)
                line.look.set()
            case Progress():
                async with self._scope() as db:
                    if await self._its_own(db, line, message.order_id):
                        await store.move(
                            db,
                            message.order_id,
                            user_id=line.user_id,
                            to="running",
                            now=self._now(),
                        )
            case Result():
                await self._finish(line, message)
            case _:
                raise _CloseLine(BAD_MESSAGE)

    @staticmethod
    async def _its_own(db: AsyncSession, line: _Line, action_id: UUID) -> bool:
        row = await store.get(db, line.user_id, action_id)
        return row is not None and row.device_id == line.device_id

    async def _finish(self, line: _Line, result: Result) -> None:
        now = self._now()
        to: store.Status = (
            "done" if result.ok else "unknown" if result.code == "unknown" else "failed"
        )
        async with self._scope() as db:
            before = await store.get(db, line.user_id, result.order_id)
            if before is None or before.device_id != line.device_id:
                log.warning("desktop.foreign_result")
                return
            given_up = before.status == "unknown"  # they were told so: this is news
            row = await store.move(
                db,
                result.order_id,
                user_id=line.user_id,
                to=to,
                now=now,
                result_code=result.code,
            )
            if row is None:
                return  # told already
            await activity.add(
                db,
                row.user_id,
                at=now,
                kind="action",
                title=row.summary,
                channel=row.channel,
                detail=None if result.ok else replies.failure(result.code),
                ref_id=row.id,
                outcome="done" if result.ok else None,
                tier=row.tier,
            )
            # Before the commit: if it can't be queued, nothing changed and the PC repeats it.
            text = replies.result(row, line.name, result)
            await tell.later(self._redis, self._keys, row, text, fresh=given_up)
        log.info("desktop.finished", kind=row.kind, status=row.status, code=result.code)
