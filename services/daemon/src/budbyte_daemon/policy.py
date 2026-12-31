"""The PC decides last: what is not allowed here doesn't run, whoever signed it."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from fnmatch import fnmatch
from itertools import pairwise
from pathlib import Path
from typing import assert_never

from budbyte_daemon.config import Config, folder_names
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

_SECRET_FILES = (
    ".env*", "*.pem", "*.key", "*.pfx", "*.p12", "*.ppk", "*.kdbx", "*.jks", "id_rsa*",
    "id_dsa*", "id_ecdsa*", "id_ed25519*", "login data*", "cookies*", "key4.db", "logins.json",
    "wallet.dat", ".netrc", "_netrc", ".git-credentials", ".npmrc", ".pypirc",
)  # fmt: skip
_SECRET_FOLDERS = {".ssh", ".aws", ".azure", ".gnupg", ".kube", ".docker", ".git", "user data"}
_SECRET_PAIRS = {("firefox", "profiles"), ("microsoft", "credentials"), ("microsoft", "protect")}


@dataclass(frozen=True, slots=True)
class Allowed:
    target: Path | str | None = None  # what to open


@dataclass(frozen=True, slots=True)
class Denied:
    code: str


def inside(path: Path, folders: Iterable[Path]) -> bool:
    """Whether the real file, behind any link, is in one of the real folders."""
    try:
        real = path.resolve(strict=True)
        return any(real.is_relative_to(f.resolve(strict=True)) for f in folders)
    except OSError:
        return False


def looks_secret(path: Path) -> bool:
    parts = [p.lower() for p in path.parts]
    return (
        any(fnmatch(parts[-1], pattern) for pattern in _SECRET_FILES)
        or not _SECRET_FOLDERS.isdisjoint(parts)
        or any(pair in _SECRET_PAIRS for pair in pairwise(parts))
    )


def _named[T](things: Mapping[str, T], name: str) -> T | None:
    wanted = name.casefold()
    return next((thing for own, thing in things.items() if own.casefold() == wanted), None)


class Policy:
    def __init__(self, config: Config) -> None:
        self._config = config

    def check(self, action: Action) -> Allowed | Denied:
        match action:
            case Status() | Lock() | Volume() | Media():
                return Allowed()
            case FindFile():
                return Allowed() if self._config.folders else Denied("not_allowed")
            case OpenApp():
                app = _named(self._config.apps, action.name)
                if app is None:
                    return Denied("not_allowed")
                return Allowed(app) if app.is_file() else Denied("not_found")
            case OpenFolder():
                folder = _named(folder_names(self._config.folders), action.name)
                if folder is None:
                    return Denied("not_allowed")
                return Allowed(folder.resolve()) if folder.is_dir() else Denied("not_found")
            case OpenSite():
                site = _named(self._config.sites, action.name)
                return Allowed(site) if site is not None else Denied("not_allowed")
            case _:
                assert_never(action)
