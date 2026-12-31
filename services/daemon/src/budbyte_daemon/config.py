"""What the owner allows on this PC. It lives in one file here and is changed only here."""

from __future__ import annotations

import os
from collections.abc import Sequence
from pathlib import Path
from typing import Annotated
from urllib.parse import urlsplit

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, ValidationError

from budbyte_protocol.actions import Name


def _program(path: Path) -> Path:
    if path.suffix.lower() != ".exe" or not path.is_absolute():
        raise ValueError("choose a program (.exe)")
    return path


def _site(url: str) -> str:
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname or "@" in parts.netloc:
        raise ValueError("a site address starts with https://")
    return url


def _absolute(path: Path) -> Path:
    if not path.is_absolute():
        raise ValueError("a folder needs its full path")
    return path


Program = Annotated[Path, AfterValidator(_program)]
Site = Annotated[str, Field(max_length=2000), AfterValidator(_site)]
Folder = Annotated[Path, AfterValidator(_absolute)]


class Config(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    folders: list[Folder] = Field(default=[], max_length=100)
    apps: dict[Name, Program] = Field(default={}, max_length=100)
    sites: dict[Name, Site] = Field(default={}, max_length=100)
    paused: bool = False
    keep_awake: bool = False


def folder_names(folders: Sequence[Path]) -> dict[str, Path]:
    """What the server and the user call each folder. The path itself stays here."""
    names: dict[str, Path] = {}
    taken: set[str] = set()
    for path in folders:
        base = (path.name or path.drive or str(path))[:90]
        name, n = base, 2
        while name.casefold() in taken:
            name, n = f"{base} ({n})", n + 1
        taken.add(name.casefold())
        names[name] = path
    return names


def write_file(path: Path, text: str) -> None:
    """Whole or not at all: a power cut must not leave half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    draft = path.with_name(path.name + ".tmp")
    draft.write_text(text, encoding="utf-8")
    os.replace(draft, path)


class ConfigStore:
    def __init__(self, folder: Path) -> None:
        self._path = folder / "config.json"

    def load(self) -> Config:
        try:
            text = self._path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return Config()
        except (OSError, UnicodeDecodeError):
            return Config(paused=True)
        try:
            return Config.model_validate_json(text)
        except ValidationError:
            # Unreadable means nothing is allowed, and paused so the owner notices.
            os.replace(self._path, self._path.with_name("config.broken.json"))
            return Config(paused=True)

    def save(self, config: Config) -> None:
        write_file(self._path, config.model_dump_json(indent=2))
