"""Everything BudByte says about a PC. Written here, never by the AI, so it is always true."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import assert_never

from pydantic import ValidationError

from budbyte_api.desktop.store import NO_ANSWER
from budbyte_api.models import DesktopAction, DesktopGrant, Device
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
from budbyte_protocol.messages import FoundFiles, PcStatus, Result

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


_FAILURES = {
    "expired": "It didn't run: the order reached your PC too late.",
    "clock_off": "It didn't run: the clock on your PC is wrong. Set it to automatic and try again.",
    "paused": "It didn't run: BudByte is paused on that PC.",
    "not_allowed": "It didn't run: that isn't on the list you allowed on the PC.",
    "not_found": "It didn't run: your PC couldn't find it.",
    "unsupported": "It didn't run: BudByte on that PC is too old for this. Update it.",
    "unknown": "I don't know if it finished: BudByte on the PC stopped in the middle.",
}


def failure(code: str) -> str:
    return _FAILURES.get(code, "It didn't work: your PC reported an error.")


def result(action: DesktopAction, pc: str, got: Result) -> str:
    """What the PC reported. Its details are read strictly: anything odd is left out."""
    if not got.ok:
        return f"{action.summary}\n{failure(got.code)}"
    try:
        if action.kind == "status":
            locked = PcStatus.model_validate(got.data).locked
            return f"{pc} is on and {'locked' if locked else 'unlocked'}."
        if action.kind == "find_file":
            return _found(pc, FoundFiles.model_validate(got.data))
    except ValidationError:
        return f"{action.summary}: done, but I couldn't read the answer."
    return f"Done ✅ {action.summary}"


def _found(pc: str, found: FoundFiles) -> str:
    if not found.files and found.more:
        return f"I ran out of time before I found it on {pc}. It may still be there."
    if not found.files and found.unread:
        return (
            f"I didn't find it on {pc}, but I couldn't read all of {_and(found.unread)}. "
            "Is a drive unplugged?"
        )
    if not found.files:
        return f"I found no such file in the folders you allowed on {pc}."
    lines = [f"• {f.name} ({f.folder})" for f in found.files]
    more = ["There may be more. A longer name narrows it down."] if found.more else []
    return "\n".join([f"On {pc}:", *lines, *more])


def overdue(action: DesktopAction) -> str:
    """For an action that time closed."""
    if action.result_code == NO_ANSWER:
        return (
            f"{action.summary}: your PC didn't answer, so it may not have run. "
            "If it did, I'll tell you when the PC is back."
        )
    if action.status == "unknown":
        return f"{action.summary}: your PC never reported back. I don't know if it finished."
    if action.decided_at is not None:
        return f"{action.summary}: it didn't run, your PC didn't pick it up in time."
    return f"{action.summary}: it didn't run, the question expired."


# --- instead of asking ---

_CAN = (
    "I can lock it, change the volume, control the music, find a file by its name, "
    "tell you if it's on, and open what you put on its lists."
)


def no_pc(channel: str) -> str:
    where = "send me /pair and that code" if channel == "telegram" else "type it under Devices"
    return (
        "No PC is connected yet, so nothing ran. "
        f"Start BudByte on your Windows PC, get a code there, then {where}."
    )


def which_pc(names: Sequence[str]) -> str:
    return f"Which PC? You have {_and(names)}."


def unknown_pc(said: str, names: Sequence[str]) -> str:
    return f'I don\'t know a PC called "{_quote(said)}". You have {_and(names)}. Nothing ran.'


def not_on_the_list(said: str, pc: str, lists: Mapping[str, Sequence[str]]) -> str:
    first = f"\"{_quote(said)}\" isn't on {pc}'s lists." if said else "Open what?"
    shown = [
        f"{title}: {', '.join(lists[what])}"
        for what, title in (("apps", "Apps"), ("folders", "Folders"), ("sites", "Sites"))
        if lists.get(what)
    ]
    if not shown:
        return (
            f"{first} They are empty. Add apps, folders and sites in the BudByte window on the PC."
        )
    return "\n".join([first, *shown, "You can add more in the BudByte window on the PC."])


def which_level() -> str:
    return "How loud? Give me a number from 0 to 100, or say mute or unmute."


def which_file() -> str:
    return "Which file? Give me a word from its name."


def unsupported() -> str:
    return f"I can't do that on your PC yet, so nothing ran. {_CAN}"


def blocked() -> str:
    return (
        "I don't do that from here: no deleting or changing files, shutting down, paying, "
        "installing, running commands or sending things to other people. Nothing ran."
    )


def forwarded() -> str:
    return (
        "Somebody else wrote that, so I won't do it on your PC. "
        "If you want it, ask me in your own words."
    )


def not_understood() -> str:
    return "I couldn't work that out just now, so nothing ran on your PC. Try again in a minute."


def one_at_a_time() -> str:
    return "One thing at a time: ask me for the rest after this."


def where_to_answer() -> str:
    return "Approve or deny it on the Approvals page."


def use_the_buttons(channel: str) -> str:
    where = "under my question" if channel == "telegram" else "on the Approvals page"
    return (
        f"Please use Approve or Deny {where}. A typed answer doesn't count, to keep your PC safe."
    )


def _quote(said: str) -> str:
    return " ".join(said.split())[:60]


def _and(names: Sequence[str]) -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


# --- pairing and /pc ---


def switched_off() -> str:
    return "Controlling a PC isn't switched on here yet."


def how_to_pair() -> str:
    return (
        "To connect a PC, start BudByte on it and tap Get a code. "
        "Then send me /pair and the code, like: /pair ABCD-EFGH"
    )


def pair_forwarded() -> str:
    return "I don't take codes from forwarded messages. Type the code you see on your own PC."


def too_many_codes() -> str:
    return "Too many codes. Wait 10 minutes and try again."


def bad_code() -> str:
    return "That code is wrong or has expired. Get a new one in the BudByte window on your PC."


def confirm_pair(name: str) -> str:
    return (
        f'Connect the PC "{_quote(name)}"? Tap the number it shows.\n\n'
        "Only do this with your own PC in front of you. If somebody sent you the code, tap Cancel."
    )


def paired(name: str) -> str:
    return (
        f"{name} is connected ✅\n"
        "In the BudByte window on the PC, choose the folders, apps and sites I may use. "
        'Then just ask, like "lock my pc". /pc pauses it.'
    )


def wrong_number() -> str:
    return "Not connected: that wasn't the number, or the code ran out. Get a new code on the PC."


def pair_cancelled() -> str:
    return "Cancelled. No PC was connected."


def pc_line(pc: Device, *, online: bool) -> str:
    return f"{pc.name}: {'paused' if pc.paused else 'on' if online else 'offline'}"


_GRANTS = {
    ("lock", ""): "lock",
    ("volume", "mute"): "mute",
    ("volume", "unmute"): "unmute",
    ("volume", "set"): "set the volume",
    ("media", "play_pause"): "play or pause",
    ("media", "next"): "next track",
    ("media", "previous"): "previous track",
}


def grant_name(grant: DesktopGrant) -> str:
    return _GRANTS.get((grant.kind, grant.target)) or f"open {grant.target}"


def always_allowed(grants: Sequence[DesktopGrant]) -> str:
    return "Always allowed: " + ", ".join(grant_name(g) for g in grants)


def pc_help() -> str:
    return f"{_CAN} Pausing stops everything until you resume."


def always() -> str:
    return "I won't ask about this one again. /pc shows what is always allowed."
