"""Everything a PC can be asked to do. The list is closed: an action that is not here cannot be
asked for, whatever a model or a message says."""

from __future__ import annotations

from typing import Annotated, Any, Literal, Self, get_args

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator

Name = Annotated[str, Field(min_length=1, max_length=100)]


class _Action(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Status(_Action):
    kind: Literal["status"] = "status"


class FindFile(_Action):
    kind: Literal["find_file"] = "find_file"
    query: str = Field(min_length=1, max_length=200)


class Lock(_Action):
    kind: Literal["lock"] = "lock"


class Volume(_Action):
    kind: Literal["volume"] = "volume"
    op: Literal["mute", "unmute", "set"]
    level: int | None = Field(default=None, ge=0, le=100)

    @model_validator(mode="after")
    def _level_goes_with_set(self) -> Self:
        if (self.op == "set") != (self.level is not None):
            raise ValueError("a level belongs to 'set', and only there")
        return self


class Media(_Action):
    kind: Literal["media"] = "media"
    op: Literal["play_pause", "next", "previous"]


class OpenApp(_Action):
    """``name`` is an entry on the PC's own list, never a path."""

    kind: Literal["open_app"] = "open_app"
    name: Name


class OpenFolder(_Action):
    kind: Literal["open_folder"] = "open_folder"
    name: Name


class OpenSite(_Action):
    kind: Literal["open_site"] = "open_site"
    name: Name


_Union = Status | FindFile | Lock | Volume | Media | OpenApp | OpenFolder | OpenSite
Action = Annotated[_Union, Field(discriminator="kind")]

# 0 runs without asking, 1 asks (and can be always allowed), 2 asks every time.
TIER: dict[str, int] = {
    "status": 0,
    "find_file": 0,
    "lock": 1,
    "volume": 1,
    "media": 1,
    "open_app": 1,
    "open_folder": 1,
    "open_site": 1,
}

_adapter: TypeAdapter[Action] = TypeAdapter(Action)


def tier_of(action: Action) -> int:
    return TIER[action.kind]


def parse_action(raw: Any) -> Action:
    """Raises ``pydantic.ValidationError`` for anything that is not exactly one known action."""
    return _adapter.validate_python(raw)


def action_kinds() -> set[str]:
    return {str(model.model_fields["kind"].default) for model in get_args(_Union)}
