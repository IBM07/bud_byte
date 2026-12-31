"""The line to the server: dial out, prove who we are, do what is asked, dial again.

Results always go through the journal, so one that is ready while the line is down is sent on
the next."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import Any, Literal
from urllib.parse import urlsplit
from uuid import UUID

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from pydantic import BaseModel, ValidationError
from websockets.asyncio.client import ClientConnection, connect
from websockets.exceptions import ConnectionClosed, InvalidHandshake

from budbyte_daemon import __version__
from budbyte_daemon.config import Config, folder_names
from budbyte_daemon.journal import Journal
from budbyte_daemon.runner import Accepted, Runner
from budbyte_protocol.messages import (
    MAX_MESSAGE_BYTES,
    PROTOCOL_VERSION,
    Catalog,
    Challenge,
    Hello,
    OrderMessage,
    Paused,
    Progress,
    Proof,
    parse_from_server,
)
from budbyte_protocol.signing import SignedOrder, challenge_text, sign_text

log = logging.getLogger(__name__)

State = Literal["connecting", "online", "offline", "removed", "outdated"]

PING_SECONDS = 30
ANSWER_SECONDS = 20
LONGEST_PAUSE = 60.0
REMOVED = 4403
OUTDATED = 4426
_LOCAL = {"localhost", "127.0.0.1", "::1"}


def line_url(server: str) -> str:
    """``https`` only, except on this very machine (development)."""
    parts = urlsplit(server)
    if parts.scheme == "https" and parts.hostname:
        return f"wss://{parts.netloc}/device/ws"
    if parts.scheme == "http" and parts.hostname in _LOCAL:
        return f"ws://{parts.netloc}/device/ws"
    raise ValueError("the server address must start with https://")


def catalog(config: Config) -> Catalog:
    """Names only. Paths and addresses stay here."""
    return Catalog(
        apps=list(config.apps), folders=list(folder_names(config.folders)), sites=list(config.sites)
    )


class Connection:
    def __init__(
        self,
        server: str,
        device_id: UUID,
        key: Ed25519PrivateKey,
        runner: Runner,
        journal: Journal,
        *,
        config: Callable[[], Config],
        on_pause: Callable[[bool], None],
        on_state: Callable[[State], None],
        sleep: Callable[[float], Awaitable[Any]] = asyncio.sleep,
    ) -> None:
        self.url = line_url(server)
        self._device_id = device_id
        self._key = key
        self._runner = runner
        self._journal = journal
        self._config = config
        self._on_pause = on_pause
        self._on_state = on_state
        self._sleep = sleep
        self._orders: asyncio.Queue[SignedOrder] = asyncio.Queue()
        self._started: list[UUID] = []
        self._news = asyncio.Event()
        self._ready = False
        self._told_paused = False
        self._told_catalog: Catalog | None = None

    def changed(self) -> None:
        """The settings changed on this PC. Call it in the connection's own thread."""
        self._news.set()

    async def run(self) -> None:
        """Until this PC is removed from the account or its program is too old."""
        work = asyncio.create_task(self._work())
        try:
            pause = 1.0
            while True:
                self._on_state("connecting")
                self._ready = False
                code = await self._session()
                if code in (REMOVED, OUTDATED):
                    self._on_state("removed" if code == REMOVED else "outdated")
                    return
                self._on_state("offline")
                if self._ready:
                    pause = 1.0
                await self._sleep(pause)
                pause = min(pause * 2, LONGEST_PAUSE)
        finally:
            work.cancel()
            await asyncio.gather(work, return_exceptions=True)

    async def _session(self) -> int | None:
        """One connection. Returns the code it was closed with, if there was one."""
        try:
            async with connect(
                self.url,
                ping_interval=PING_SECONDS,
                ping_timeout=ANSWER_SECONDS,
                max_size=MAX_MESSAGE_BYTES,
            ) as ws:
                await self._greet(ws)
                await self._keep(ws)
        except ConnectionClosed as closed:
            code = closed.rcvd.code if closed.rcvd is not None else None
            log.info("line closed: %s", code)
            return code
        except (OSError, TimeoutError, InvalidHandshake, ValidationError) as exc:
            log.info("no line: %s", type(exc).__name__)
        return None

    async def _greet(self, ws: ClientConnection) -> None:
        async with asyncio.timeout(ANSWER_SECONDS):
            await _say(
                ws,
                Hello(
                    protocol=PROTOCOL_VERSION, app_version=__version__, device_id=self._device_id
                ),
            )
            challenge = parse_from_server(await ws.recv())
            if not isinstance(challenge, Challenge):
                raise TimeoutError("no challenge")
            self._runner.server_time(challenge.at)
            proof = sign_text(self._key, challenge_text(self._device_id, challenge.nonce))
            await _say(ws, Proof(signature=proof))
            for result in await asyncio.to_thread(self._journal.to_report):
                await _say(ws, result)
                self._journal.reported(result.order_id)
            self._told_paused, self._told_catalog = False, None
            await self._tell_settings(ws)
        self._ready = True
        self._on_state("online")

    async def _tell_settings(self, ws: ClientConnection) -> None:
        config = self._config()
        if config.paused != self._told_paused:
            self._told_paused = config.paused
            await _say(ws, Paused(paused=config.paused))
        names = catalog(config)
        if names != self._told_catalog:
            self._told_catalog = names
            await _say(ws, names)

    async def _keep(self, ws: ClientConnection) -> None:
        jobs = [asyncio.create_task(self._listen(ws)), asyncio.create_task(self._tell(ws))]
        try:
            done, _ = await asyncio.wait(jobs, return_when=asyncio.FIRST_COMPLETED)
            for job in done:
                job.result()
        finally:
            for job in jobs:
                job.cancel()
            await asyncio.gather(*jobs, return_exceptions=True)

    async def _listen(self, ws: ClientConnection) -> None:
        while True:
            message = parse_from_server(await ws.recv())
            if isinstance(message, OrderMessage):
                self._orders.put_nowait(message.order)
            elif isinstance(message, Paused):
                self._told_paused = message.paused
                self._on_pause(message.paused)

    async def _tell(self, ws: ClientConnection) -> None:
        while True:
            await self._news.wait()
            self._news.clear()
            while self._started:
                await _say(ws, Progress(order_id=self._started.pop(0)))
            for result in await asyncio.to_thread(self._journal.unsent):
                await _say(ws, result)
                self._journal.reported(result.order_id)
            await self._tell_settings(ws)

    async def _work(self) -> None:
        """One order at a time, in their order. Goes on while the line is down."""
        while True:
            signed = await self._orders.get()
            try:
                got = await asyncio.to_thread(self._runner.accept, signed)
                if isinstance(got, Accepted):
                    self._started.append(got.order_id)
                    self._news.set()
                    await asyncio.to_thread(self._runner.do, got)
            except Exception as exc:  # the next order must still be heard
                log.error("an order broke: %s", type(exc).__name__)
            self._news.set()


async def _say(ws: ClientConnection, message: BaseModel) -> None:
    await ws.send(message.model_dump_json())
