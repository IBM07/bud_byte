"""From a signed order to a result. Nothing else in the program can touch the PC."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Protocol, assert_never
from uuid import UUID

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from budbyte_daemon.config import Config, folder_names
from budbyte_daemon.files import find
from budbyte_daemon.journal import Journal
from budbyte_daemon.policy import Denied, Policy
from budbyte_protocol.actions import (
    Action,
    FindFile,
    Lock,
    Media,
    OpenApp,
    OpenFolder,
    OpenSite,
    Status,
    Volume,
)
from budbyte_protocol.messages import PcStatus, Result
from budbyte_protocol.signing import (
    ExpiredError,
    OrderError,
    SignedOrder,
    UnsupportedError,
    open_order,
)

log = logging.getLogger(__name__)

CLOCK_TOLERANCE = timedelta(seconds=30)


class Machine(Protocol):
    """The few things this program can do to the PC."""

    def is_locked(self) -> bool: ...
    def lock(self) -> None: ...
    def mute(self, on: bool) -> None: ...
    def set_volume(self, percent: int) -> None: ...
    def media(self, op: str) -> None: ...
    def start_app(self, path: Path) -> None: ...
    def open_folder(self, path: Path) -> None: ...
    def open_site(self, url: str) -> None: ...
    def keep_awake(self, on: bool) -> None: ...


@dataclass(frozen=True, slots=True)
class Accepted:
    """Checked and written down; ``Runner.do`` may run it, once."""

    order_id: UUID
    action: Action
    target: Path | str | None


class Runner:
    def __init__(
        self,
        device_id: UUID,
        server_key: Ed25519PublicKey,
        journal: Journal,
        machine: Machine,
        *,
        config: Callable[[], Config],
        now: Callable[[], datetime],
        clock: Callable[[], float] = time.monotonic,
        on_end: Callable[[str, str], None] = lambda _kind, _code: None,
    ) -> None:
        self._device_id = device_id
        self._server_key = server_key
        self._journal = journal
        self._machine = machine
        self._config = config
        self._now = now
        self._on_end = on_end  # (kind, code), for the notice on this PC
        self._clock = clock
        self._server_time: tuple[datetime, float] | None = None  # and when we heard it

    def server_time(self, at: datetime) -> None:
        self._server_time = at, self._clock()

    def clock_offset(self) -> timedelta:
        """This PC minus the server, as of now: the owner may have set the clock since."""
        if self._server_time is None:
            return timedelta(0)
        at, heard = self._server_time
        return self._now() - at - timedelta(seconds=self._clock() - heard)

    def run(self, signed: SignedOrder) -> Result | None:
        got = self.accept(signed)
        return self.do(got) if isinstance(got, Accepted) else got

    def accept(self, signed: SignedOrder) -> Accepted | Result | None:
        """None: not ours to answer (forged, for another PC, or seen before)."""
        code = None
        action = None
        try:
            order = open_order(self._server_key, signed, device_id=self._device_id, now=self._now())
            order_id, action = order.id, order.action
        except ExpiredError as late:
            order_id, code = late.order_id, "expired"
        except UnsupportedError as unknown:
            order_id, code = unknown.order_id, "unsupported"
        except (OrderError, ValueError) as exc:
            log.warning("order refused: %s", type(exc).__name__)
            return None
        if code != "unsupported" and abs(self.clock_offset()) > CLOCK_TOLERANCE:
            code = "clock_off"
        if not self._journal.begin(order_id, action.kind if action else code or "order"):
            return None
        config = self._config()
        if code is None and config.paused:
            code = "paused"
        if action is None or code is not None:
            return self._end(order_id, action.kind if action else "order", code or "error")
        try:
            allowed = Policy(config).check(action)
        except Exception as exc:  # a folder that can't be read, say. Its text may name a path.
            log.warning("%s not checked: %s", action.kind, type(exc).__name__)
            return self._end(order_id, action.kind, "error")
        if isinstance(allowed, Denied):
            return self._end(order_id, action.kind, allowed.code)
        return Accepted(order_id, action, allowed.target)

    def do(self, job: Accepted) -> Result:
        try:
            data = self._act(job.action, job.target)
        except Exception as exc:  # its text may name a path, so only the kind of error is kept
            log.warning("%s failed: %s", job.action.kind, type(exc).__name__)
            return self._end(job.order_id, job.action.kind, "error")
        return self._end(job.order_id, job.action.kind, "ok", data)

    def _end(
        self, order_id: UUID, kind: str, code: str, data: dict[str, Any] | None = None
    ) -> Result:
        result = Result(order_id=order_id, ok=code == "ok", code=code, data=data or {})
        self._journal.finish(result)
        self._on_end(kind, code)
        return result

    def _act(self, action: Action, target: Path | str | None) -> dict[str, Any] | None:
        pc = self._machine
        match action:
            case Status():
                return PcStatus(locked=pc.is_locked()).model_dump(mode="json")
            case FindFile():
                folders = folder_names(self._config().folders)
                return find(action.query, folders).model_dump(mode="json")
            case Lock():
                pc.lock()
            case Volume(op="set", level=int() as level):
                pc.set_volume(level)
            case Volume():
                pc.mute(action.op == "mute")
            case Media():
                pc.media(action.op)
            case OpenApp():
                assert isinstance(target, Path)
                pc.start_app(target)
            case OpenFolder():
                assert isinstance(target, Path)
                pc.open_folder(target)
            case OpenSite():
                assert isinstance(target, str)
                pc.open_site(target)
            case _:
                assert_never(action)
        return None
