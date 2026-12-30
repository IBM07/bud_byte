"""What the buddy says about forgetting. Written by code, not by a model.

Live (issue 29), the model promised buttons that weren't there and then said "I've removed
both" while nothing was deleted. Deleting only ever happens when the user taps a button."""

from __future__ import annotations

import re
from collections.abc import Sequence

ASK = "I couldn't find which saved memory you mean. What should I forget?"
IN_PROFILE = (
    "It's in your profile too. You can edit that on the Memory page; I never change it by myself."
)

_CLAIMS = re.compile(
    r"\bbuttons?\b"
    r"|\b(?:i|i've|i have|i'll|i will|i can)\s+(?!never\b|not\b)(?:\w+\s+)?"
    r"(?:removed?|deleted?|erased?|cleared?|forgot|forgotten|forget)\b"
    r"|\b(?:is|are|was|were|been|both|now)\s+(?!never\b|not\b)(?:\w+\s+)?"
    r"(?:removed|deleted|erased|cleared|forgotten)\b"
    r"|\b(?:both|they|they're|it|it's|that|that's|memory|memories)\s+(?:(?:is|are)\s+)?"
    r"(?:now\s+)?gone\b"
)
# Words that name nothing. A request made only of these is about what was just said.
_POINTING_WORDS = """
please can could would you just now ok okay yes yeah no sorry i want to need so then and
forget delete remove erase drop clear stop remembering remember don't dont do not
it its it's that this these those them they both all everything every one ones two of
the last thing things memory memories fact facts saved from your about wrong
too also again for me give show button buttons
alright allright right hey hi cool well hmm hm um uh oh ah actually great nice good thanks thank
buddy sure fine maybe wait pls plz kindly anyway btw really yep yeah yup nah nope
"""
_POINTING = frozenset(_POINTING_WORDS.split())
# What a message can end in when it is about what was just said.
_THIS = frozenset(["this", "that", "it", "them", "those", "these", "both"])
_AFTER_WORDS = "please pls plz now ok okay thanks thank you buddy again too"
_AFTER_THIS = frozenset(_AFTER_WORDS.split())
POINTING_WORDS = 6
ANSWER_WORDS = 8
_DECLINES = frozenset({"no", "nothing", "never", "nevermind", "none", "skip", "cancel", "stop"})
_WORD = re.compile(r"[^\W_]+(?:'[^\W_]+)?")


def forget_reply(labels: Sequence[str], *, in_profile: bool = False) -> str:
    """The reply above the Forget buttons; ``ASK`` when there is nothing to offer."""
    if not labels:
        return ASK
    if len(labels) == 1:
        text = f'I have this saved: "{labels[0]}". Tap the button to forget it.'
    else:
        text = f"I found {len(labels)} saved things. Tap each one you want me to forget."
    return f"{text}\n{IN_PROFILE}" if in_profile else text


def claims_forgotten(reply: str) -> bool:
    """Whether a reply says something was (or will be) deleted, or talks about a button."""
    return _CLAIMS.search(reply.replace("\u2019", "'").lower()) is not None


def points_back(text: str) -> bool:
    """ "forget it", "both": the words themselves don't say what to forget."""
    words = _WORD.findall(text.replace("\u2019", "'").lower())
    return bool(words) and all(w in _POINTING for w in words)


def ends_pointing(text: str) -> bool:
    """ "righty scrap that": short and it ends in "that", so it can be about what was just said.
    Its other words may still name something: search for those first."""
    words = _WORD.findall(text.replace("\u2019", "'").lower())
    if len(words) > POINTING_WORDS:
        return False
    while words and words[-1] in _AFTER_THIS:
        words.pop()
    return bool(words) and words[-1] in _THIS


def answers_ask(text: str) -> bool:
    """Whether a message can be the answer to ``ASK``: a few words naming a thing. A new
    subject must not be taken for something to delete."""
    words = _WORD.findall(text.replace("\u2019", "'").lower())
    return 0 < len(words) <= ANSWER_WORDS and "?" not in text and words[0] not in _DECLINES


def in_profile(content: str, profile: str) -> bool:
    """Whether one line of the profile holds the words of this memory."""
    words = {w for w in _WORD.findall(content.lower()) if len(w) >= 4 or w.isdigit()}
    return bool(words) and any(
        words <= set(_WORD.findall(line.lower())) for line in profile.splitlines()
    )
