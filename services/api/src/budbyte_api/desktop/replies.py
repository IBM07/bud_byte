"""Everything BudByte says about a PC. Written here, never by the AI, so it is always true."""

from __future__ import annotations

from typing import assert_never

from budbyte_api.models import DesktopAction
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

_TRACK = {
    "play_pause": "Play or pause the music on {pc}",
    "next": "Skip to the next track on {pc}",
    "previous": "Go back a track on {pc}",
}


def summary(action: Action, pc: str) -> str:
    """One line for the question, the approvals list and the activity log."""
    match action:
        case Status():
            return f"Check on {pc}"
        case FindFile():
            return f"Look for a file on {pc}"  # not its name: this line goes in the log
        case Lock():
            return f"Lock {pc}"
        case Volume(op="set"):
            return f"Set the volume on {pc} to {action.level}%"
        case Volume():
            return f"{'Mute' if action.op == 'mute' else 'Unmute'} {pc}"
        case Media():
            return _TRACK[action.op].format(pc=pc)
        case OpenApp() | OpenFolder() | OpenSite():
            return f"Open {action.name} on {pc}"
        case _:
            assert_never(action)


def detail(action: Action) -> str:
    """The exact action, for whoever wants to check before saying yes."""
    match action:
        case Status():
            return "Reads whether it is on, locked and paused"
        case FindFile():
            return f"File names with: {action.query}"
        case Lock():
            return "Windows lock screen"
        case Volume():
            return "System volume"
        case Media():
            return "The media key on the keyboard"
        case OpenApp():
            return f"App on this PC's list: {action.name}"
        case OpenFolder():
            return f"Folder on this PC's list: {action.name}"
        case OpenSite():
            return f"Site on this PC's list: {action.name}"
        case _:
            assert_never(action)


def ask(action: DesktopAction) -> str:
    return f"{action.summary}?\n{action.detail}\n\nLow risk · expires in 10 min"


def offline(pc: str) -> str:
    return f"{pc} is offline, so I can't do that now. Nothing ran."


def paused(pc: str) -> str:
    return f"{pc} is paused, so I left it alone. Resume it with /pc or in Settings."


def removed() -> str:
    return "That PC isn't connected to your account any more. Nothing ran."


def too_many() -> str:
    return "That's 60 PC actions in an hour, which is the limit. Try again a bit later."


def not_available() -> str:
    return "Controlling a PC isn't open for your account yet."


def approved(action: DesktopAction) -> str:
    return f"OK: {action.summary}…"


def denied(action: DesktopAction) -> str:
    return f"OK, I won't. ({action.summary})"


def expired() -> str:
    return "That question has expired, so it didn't run. Ask me again if you still want it."


def already() -> str:
    return "That was already answered."


def gone() -> str:
    return "I can't find that request any more."


def overdue(action: DesktopAction) -> str:
    """For an action that time closed."""
    if action.status == "unknown":
        return f"{action.summary}: your PC never reported back. I don't know if it finished."
    if action.decided_at is not None:
        return f"{action.summary}: it didn't run, your PC didn't pick it up in time."
    return f"{action.summary}: it didn't run, the question expired."
