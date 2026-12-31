"""What the owner allows on this PC. It lives in one file here and is changed only here."""

from __future__ import annotations

import itertools
import os
import re
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Annotated, Literal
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
    for path in folders:
        names[_free((path.name or path.drive or str(path))[:90], names)] = path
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


class SettingError(Exception):
    """Its text is shown to the owner as it is."""


def _with(config: Config, **changes: object) -> Config:
    try:
        return Config.model_validate({**config.model_dump(), **changes})
    except ValidationError as exc:
        wrong = exc.errors()[0]
        if wrong["type"] == "too_long":
            raise SettingError("That list is full.") from exc
        raise SettingError(wrong["msg"].removeprefix("Value error, ").capitalize()) from exc


def _free(name: str, taken: Iterable[str]) -> str:
    """``name``, or ``name (2)`` when something else already has it."""
    used = {t.casefold() for t in taken}
    names = itertools.chain([name], (f"{name} ({n})" for n in itertools.count(2)))
    return next(n for n in names if n.casefold() not in used)


def add_folder(config: Config, path: Path) -> Config:
    return config if path in config.folders else _with(config, folders=[*config.folders, path])


def add_app(config: Config, path: Path) -> Config:
    if path in config.apps.values():
        return config
    return _with(config, apps={**config.apps, _free(path.stem[:90], config.apps): path})


def add_site(config: Config, typed: str) -> Config:
    typed = typed.strip()
    url = typed if "://" in typed else f"https://{typed}"
    try:
        host = urlsplit(url).hostname or ""
    except ValueError:
        host = ""
    if "." not in host or any(c.isspace() for c in url) or not re.fullmatch(r"[\w.-]+", host):
        raise SettingError("Type a site address, like youtube.com")
    if url in config.sites.values():
        return config
    name = _free(host.removeprefix("www.")[:90], config.sites)
    return _with(config, sites={**config.sites, name: url})


def remove(config: Config, what: Literal["folders", "apps", "sites"], name: str) -> Config:
    if what == "folders":
        return _with(config, folders=[f for f in config.folders if str(f) != name])
    things: dict[str, object] = dict(getattr(config, what))
    things.pop(name, None)
    return _with(config, **{what: things})
