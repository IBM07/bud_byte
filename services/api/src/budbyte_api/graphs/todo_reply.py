"""Last line of defence on to-do replies: never deny a change that really happened.

With old "I can't set reminders yet" replies in the chat, gpt-oss-120b said so again in 3 of 4
live tries, right after the to-do was added. The turn note tells it better; this check makes
sure. A false alarm costs only a plainer reply. Evals judge the model without it."""

from __future__ import annotations

import re
from collections.abc import Sequence

from budbyte_api.graphs.state import TodoContext

# A fixed list: with any word allowed, "I hope you can't forget it" would count as a denial.
_ADVERB = r"(?:(?:still|currently|unfortunately|sadly|also|just|really|actually|yet)\s+)*"
_CANNOT = (
    rf"\bi(?:'m|\s+am)?\s+{_ADVERB}(?:can't|cannot|can not|not able|unable|not yet able|"
    rf"don't\s+{_ADVERB}have|won't be able|couldn't|wasn't able)\b(?!\s+wait)"
)
_ABOUT = r"remind|nudge|alert|notif|\bset\b|\badd|schedul|\bmove|\bsave|to-do|\blist\b|\bthat yet\b"
_DENIALS = (
    re.compile(rf"{_CANNOT}.*(?:{_ABOUT})"),
    re.compile(r"\b(?:reminders?|nudges?)\b.*\b(?:aren't|isn't|are not|is not|not yet)\b"),
    re.compile(r"\b(?:reminders?|nudges?)\s+(?:can't|cannot|can not)\b"),
    re.compile(r"\bcoming soon\b"),
)
# One reminder, promised twice. Live: "...set for 8:00 am. I've also set a reminder for you in
# 2 minutes" and "with a reminder, and I'll ping you again in 2 minutes".
_AGAIN = re.compile(r"\b(?:also|again|another|as well|too)\b")
_PROMISE = re.compile(r"\bi(?:'ll|'ve|\s+will|\s+have)\b.*\b(?:ping|remind|nudge|alert|notify)")
_SENTENCE = re.compile(r"[.!?\n]+(?:\s|$)|[;—]")
ZONE_SENTENCE = (
    "I read that time as UTC because I don't know your time zone yet: send /timezone and your "
    "city on Telegram, or open the web app once."
)


def confirmation(todo: TodoContext | None) -> str | None:
    """What to say when the model gets it wrong. None unless every change worked."""
    if todo is None or todo["mode"] != "changed" or not todo["lines"]:
        return None
    lines = [" ".join(line.split()) for line in todo["lines"]]
    if any(line.startswith("Not ") for line in lines):
        return None
    text = f"Got it. {lines[0]}" if len(lines) == 1 else "\n".join(["Got it:", *lines])
    return f"{text}\n{ZONE_SENTENCE}" if todo.get("zone_hint") else text


def held_reply(todo: TodoContext, saved: Sequence[str] = ()) -> str:
    """The whole reply when a reminder will not come at the time asked. The model named the
    right time and then promised the wrong one too, so it isn't asked. ``saved``: memories."""
    text = confirmation(todo)
    if text is None:
        lines = ["Here's what happened:", *(" ".join(line.split()) for line in todo["lines"])]
        text = "\n".join([*lines, *([ZONE_SENTENCE] if todo.get("zone_hint") else [])])
    return "\n".join([text, *(f"I'll remember: {' '.join(item.split())}" for item in saved)])


def promises_twice(reply: str) -> bool:
    """Whether the reply promises a second reminder next to the one that was set."""
    text = reply.replace("\u2019", "'").lower()
    return any(_PROMISE.search(s) and _AGAIN.search(s) for s in _SENTENCE.split(text))


def denies(reply: str) -> bool:
    """Whether the reply says the to-do or its reminder could not be made."""
    text = reply.replace("\u2019", "'").lower()
    return any(p.search(s) for s in _SENTENCE.split(text) for p in _DENIALS)
