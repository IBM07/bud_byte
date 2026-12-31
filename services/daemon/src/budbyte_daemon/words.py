"""What the program says on this PC. No file, site or folder names: a notice can be seen by
anyone looking at the screen."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from budbyte_daemon.engine import Status

REMOVED = "This PC was removed from your BudByte account."
OUTDATED = "BudByte on this PC is too old. Get the new version to keep using it."

STATES = {
    "unpaired": "Not connected to an account yet",
    "pairing": "Waiting for you on your phone…",
    "connecting": "Connecting…",
    "online": "Connected",
    "offline": "No connection. Trying again…",
    "outdated": "Needs an update",
}
PAIRING = {
    "denied": "That was the wrong number. Start again to get a new code.",
    "expired": "The code ran out. Start again to get a new one.",
    "refused": "BudByte didn't accept this PC. Check its name and try again in 10 minutes.",
}
NO_SERVER = "I can't reach BudByte. Check the internet connection and try again."

_DONE = {
    "status": "Checked on this PC",
    "find_file": "Looked for a file",
    "lock": "Locked this PC",
    "volume": "Changed the volume",
    "media": "Pressed a media key",
    "open_app": "Opened an app",
    "open_folder": "Opened a folder",
    "open_site": "Opened a site",
}
_TRIED = {
    "status": "check on this PC",
    "find_file": "look for a file",
    "lock": "lock this PC",
    "volume": "change the volume",
    "media": "press a media key",
    "open_app": "open an app",
    "open_folder": "open a folder",
    "open_site": "open a site",
}
_WHY = {
    "not_allowed": "it isn't on your list",
    "not_found": "it isn't there any more",
    "paused": "BudByte is paused",
    "expired": "the order came too late",
    "clock_off": "the clock on this PC is wrong",
    "unsupported": "this version doesn't know how",
}


def notice(kind: str, code: str) -> str:
    if code == "ok":
        return _DONE.get(kind, "Did what you asked")
    return f"BudByte didn't {_TRIED.get(kind, 'do that')}: {_WHY.get(code, 'something went wrong')}"


def entry(kind: str, code: str | None) -> str:
    """One line in the list of recent actions."""
    if code is None:
        return f"{_DONE.get(kind, 'An action')} (running)"
    if code == "unknown":
        return f"Started to {_TRIED.get(kind, 'do something')}, then BudByte stopped"
    return notice(kind, code)


def headline(status: Status) -> str:
    if status.paused and status.owner is not None:
        return "Paused. BudByte does nothing on this PC"
    return STATES[status.state]
