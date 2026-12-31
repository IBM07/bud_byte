"""A PC that only writes down what was done to it."""

from __future__ import annotations

from pathlib import Path
from typing import Any


class FakeMachine:
    def __init__(self) -> None:
        self.did: list[tuple[Any, ...]] = []
        self.locked = False
        self.broken = False

    def _do(self, *what: Any) -> None:
        if self.broken:
            raise OSError("C:/private/path failed")
        self.did.append(what)

    def is_locked(self) -> bool:
        return self.locked

    def lock(self) -> None:
        self._do("lock")

    def mute(self, on: bool) -> None:
        self._do("mute", on)

    def set_volume(self, percent: int) -> None:
        self._do("volume", percent)

    def media(self, op: str) -> None:
        self._do("media", op)

    def start_app(self, path: Path) -> None:
        self._do("app", path)

    def open_folder(self, path: Path) -> None:
        self._do("folder", path)

    def open_site(self, url: str) -> None:
        self._do("site", url)

    def keep_awake(self, on: bool) -> None: ...
