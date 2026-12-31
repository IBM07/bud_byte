"""What travels over the connection, one JSON message at a time.

connect:  PC Hello -> server Challenge -> PC Proof -> any late Results -> PC Catalog (ready)
running:  server OrderMessage -> PC Progress -> PC Result"""

from __future__ import annotations

from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, TypeAdapter

from budbyte_protocol.actions import Name
from budbyte_protocol.signing import SignedOrder

PROTOCOL_VERSION = 1
MAX_MESSAGE_BYTES = 64 * 1024

Names = Annotated[list[Name], Field(max_length=100)]


class _Message(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Hello(_Message):
    type: Literal["hello"] = "hello"
    protocol: int
    app_version: str = Field(max_length=40)
    device_id: UUID


class Proof(_Message):
    type: Literal["proof"] = "proof"
    signature: str = Field(max_length=200)


class Catalog(_Message):
    """What the owner allowed on this PC, by name. Paths and addresses stay on the PC."""

    type: Literal["catalog"] = "catalog"
    apps: Names = []
    folders: Names = []
    sites: Names = []
    locked: bool = False


class Progress(_Message):
    type: Literal["progress"] = "progress"
    order_id: UUID
    state: Literal["running"] = "running"


class Result(_Message):
    type: Literal["result"] = "result"
    order_id: UUID
    ok: bool
    code: str = Field(pattern=r"^[a-z_]{1,40}$")  # safe to log; details go in ``data``
    data: dict[str, Any] = {}


class PcStatus(_Message):
    """``Result.data`` of a status action."""

    locked: bool


class FoundFile(_Message):
    name: str = Field(max_length=300)
    folder: Name  # an allowed folder's name, never a path


class FoundFiles(_Message):
    """``Result.data`` of a find_file action."""

    files: list[FoundFile] = Field(default=[], max_length=5)
    more: bool = False  # it stopped early: five found, or out of time
    unread: Names = []  # allowed folders it could not read all of


class Challenge(_Message):
    type: Literal["challenge"] = "challenge"
    nonce: str = Field(max_length=100)
    at: AwareDatetime  # the server's time, so the PC can tell when its own clock is wrong


class OrderMessage(_Message):
    type: Literal["order"] = "order"
    order: SignedOrder


class Paused(_Message):
    """Sent both ways: paused in the tray, on Telegram or on the web."""

    type: Literal["paused"] = "paused"
    paused: bool


FromDevice = Annotated[
    Hello | Proof | Catalog | Progress | Result | Paused, Field(discriminator="type")
]
FromServer = Annotated[Challenge | OrderMessage | Paused, Field(discriminator="type")]

_from_device: TypeAdapter[FromDevice] = TypeAdapter(FromDevice)
_from_server: TypeAdapter[FromServer] = TypeAdapter(FromServer)


def parse_from_device(raw: str | bytes) -> FromDevice:
    return _from_device.validate_json(raw)


def parse_from_server(raw: str | bytes) -> FromServer:
    return _from_server.validate_json(raw)
