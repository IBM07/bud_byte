"""Last line of defence on to-do replies: never deny a change that really happened.

With old "I can't set reminders yet" replies in the chat, gpt-oss-120b said so again in 3 of 4
live tries, right after the to-do was added. The turn note tells it better; this check makes
sure. A false alarm costs only a plainer reply. Evals judge the model without it."""

from __future__ import annotations

import re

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


def denies(reply: str) -> bool:
    """Whether the reply says the to-do or its reminder could not be made."""
    text = reply.replace("\u2019", "'").lower()
    return any(p.search(s) for s in _SENTENCE.split(text) for p in _DENIALS)
