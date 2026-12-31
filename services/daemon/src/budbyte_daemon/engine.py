"""The program behind the tray icon. It runs in one thread with its own loop; the icon and the
window call the few methods marked "any thread" and get told about every change."""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, Protocol

import httpx

from budbyte_daemon import words
from budbyte_daemon.config import Config, ConfigStore
from budbyte_daemon.connection import Connection, State
from budbyte_daemon.journal import Journal
from budbyte_daemon.keys import Keys
from budbyte_daemon.pairing import Identity, IdentityStore, PairingError, pair
from budbyte_daemon.runner import Machine, Runner
from budbyte_protocol.signing import public_key_from_text

log = logging.getLogger(__name__)

Show = Callable[[str, str], None]


@dataclass(frozen=True, slots=True)
class Status:
    state: Literal["unpaired", "pairing", "connecting", "online", "offline", "outdated"]
    owner: str | None
    paused: bool
    problem: str | None = None  # why the last pairing failed


class Line(Protocol):
    def changed(self) -> None: ...
    async def run(self) -> None: ...


class Engine:
    def __init__(
        self,
        folder: Path,
        keys: Keys,
        machine: Machine,
        *,
        server: str,
        on_change: Callable[[Status], None],
        on_notice: Callable[[str], None],
        make_line: Callable[..., Line] = Connection,
        pair_with: Callable[..., Awaitable[Identity]] = pair,
    ) -> None:
        self.identities = IdentityStore(folder)
        self.journal = Journal(folder / "journal.db", now=lambda: datetime.now(UTC))
        self._configs = ConfigStore(folder)
        self.config = self._configs.load()
        self._keys = keys
        self._machine = machine
        self._server = server
        self._on_change = on_change
        self._on_notice = on_notice
        self._make_line = make_line
        self._pair_with = pair_with
        self._line: Line | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._job: asyncio.Task[None] | None = None
        self._wanted: tuple[str, Show] | None = None
        self._again = asyncio.Event()
        self._quit = asyncio.Event()
        self.status = Status("unpaired", None, paused=self.config.paused)

    # --- any thread ---

    def pair(self, name: str, show: Show) -> None:
        self._call(self._start_pairing, name, show)

    def unpair(self) -> None:
        self._call(self._forget_and_restart)

    def save(self, config: Config) -> None:
        """New settings from the window. They count from the very next order."""
        self.config = config
        self._configs.save(config)
        self._call(self._tell_line)

    def set_paused(self, paused: bool) -> None:
        self.save(self.config.model_copy(update={"paused": paused}))

    def quit(self) -> None:
        self._call(self._quit.set)

    def _call(self, what: Callable[..., None], *args: Any) -> None:
        if self._loop is not None:
            # The loop is gone when the program is closing.
            with contextlib.suppress(RuntimeError):
                self._loop.call_soon_threadsafe(what, *args)

    # --- the engine's own thread ---

    async def run(self) -> None:
        self._loop = asyncio.get_running_loop()
        quitting = asyncio.create_task(self._quit.wait())
        awake = asyncio.create_task(self._keep_awake())
        try:
            while not self._quit.is_set():
                self._again.clear()
                self._job = asyncio.create_task(self._once())
                await asyncio.wait({self._job, quitting}, return_when=asyncio.FIRST_COMPLETED)
                self._job.cancel()
                await asyncio.wait({self._job})
                if not self._job.cancelled() and (exc := self._job.exception()) is not None:
                    log.error("engine: %s", type(exc).__name__)
                    await asyncio.sleep(1)
        finally:
            for task in (quitting, awake):
                task.cancel()
            await asyncio.gather(quitting, awake, return_exceptions=True)
            self.journal.close()

    async def _once(self) -> None:
        """Be paired and connected, or wait until something changes that."""
        if self._wanted is not None:
            (name, show), self._wanted = self._wanted, None
            await self._pair(name, show)
        identity = self.identities.load()
        key = self._keys.load(identity.device_id) if identity is not None else None
        if identity is None or key is None:
            self.identities.forget()
            self._set(state="unpaired", owner=None)
            await self._again.wait()
            return
        self._set(owner=identity.owner, problem=None)
        runner = Runner(
            identity.device_id,
            public_key_from_text(identity.server_key),
            self.journal,
            self._machine,
            config=lambda: self.config,
            now=lambda: datetime.now(UTC),
            on_end=lambda kind, code: self._on_notice(words.notice(kind, code)),
        )
        self._line = self._make_line(
            server=identity.server,
            device_id=identity.device_id,
            key=key,
            runner=runner,
            journal=self.journal,
            config=lambda: self.config,
            on_pause=self.set_paused,
            on_state=self._on_state,
        )
        try:
            await self._line.run()
        finally:
            self._line = None
        if self.status.state == "outdated":
            self._on_notice(words.OUTDATED)
            await self._again.wait()

    async def _pair(self, name: str, show: Show) -> None:
        self._set(state="pairing", owner=None, problem=None)
        try:
            async with httpx.AsyncClient(timeout=70) as http:  # a sleeping server wakes slowly
                identity = await self._pair_with(http, self._server, name, self._keys, show=show)
        except PairingError as exc:
            self._set(problem=words.PAIRING[exc.code])
        except (httpx.HTTPError, OSError, KeyError, ValueError) as exc:
            log.warning("pairing failed: %s", type(exc).__name__)
            self._set(problem=words.NO_SERVER)
        else:
            self.identities.save(identity)

    def _on_state(self, state: State) -> None:
        if state == "removed":
            self._forget()
            self._on_notice(words.REMOVED)
            self._set(state="unpaired", owner=None)
        else:
            self._set(state=state)

    def _set(self, **changes: Any) -> None:
        status = replace(self.status, paused=self.config.paused, **changes)
        if status != self.status:
            self.status = status
            self._on_change(status)

    def _start_pairing(self, name: str, show: Show) -> None:
        self._wanted = (name, show)
        self._restart()

    def _restart(self) -> None:
        self._again.set()
        if self._job is not None:
            self._job.cancel()

    def _forget(self) -> None:
        identity = self.identities.load()
        if identity is not None:
            self._keys.delete(identity.device_id)
        self.identities.forget()
        self.journal.forget()

    def _forget_and_restart(self) -> None:
        self._forget()
        self._restart()

    def _tell_line(self) -> None:
        self._set()
        if self._line is not None:
            self._line.changed()

    async def _keep_awake(self) -> None:
        """Windows forgets the wish when this thread ends, so it can't be left behind."""
        while True:
            try:
                self._machine.keep_awake(self.config.keep_awake)
            except OSError as exc:
                log.warning("keep awake: %s", type(exc).__name__)
            await asyncio.sleep(60)
