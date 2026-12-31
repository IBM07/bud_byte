"""Saving on request: what "yes" and "get it done" refer to, and what to say when it is known.

Live (issue 31): "Remember that I love mathematics" was answered with "Nothing is saved yet"
because it had been saved a minute before, and "get it done" with "I can't add anything to
memory, that feature is coming soon"."""

from __future__ import annotations

import re
from collections.abc import Sequence

from budbyte_api.graphs.forget_reply import words_of
from budbyte_api.graphs.state import Turn
from budbyte_api.graphs.todo_reply import CANNOT, SENTENCE
from budbyte_api.memory.config import KNOWN_COS
from budbyte_api.memory.store import adds_details
from budbyte_api.memory.types import Recalled

CAN_REMEMBER = (
    "I can remember things for you. Tell me what to keep, "
    'for example: "remember that my locker number is 42".'
)
GO_AHEAD_WORDS = 10
LOOK_BACK = 3  # how many of the user's earlier messages "it" can be
MIN_CHARS = 12  # shorter than this holds nothing to save

_YES_WORDS = "yes yeah yep yup ya sure ok okay alright definitely absolutely please"
_DO_WORDS = "do done ahead happen"
_SAVE_WORDS = "save remember add note store keep put"
_FILLER_WORDS = """
all right then so and well cool great good now just thanks thank buddy budbyte pls it it's
that this these those them in into to the your my memory memories down for me i want would like
you can could will go get make of course
"""
_YES = frozenset(_YES_WORDS.split())
_DO = frozenset(_DO_WORDS.split())
_SAVE = frozenset(_SAVE_WORDS.split())
_FILLER = frozenset(_FILLER_WORDS.split())
_GO_AHEAD = _YES | _DO | _SAVE | _FILLER
# "do you remember that?" asks for something; "remember to do it" is a to-do.
_NOT_SAVING = re.compile(r"\bdo you\b|\bremember to\b|^you remember\b")
_NAMES_IT = re.compile(
    r"\b(?:remember|save)\s+(?:that|it)\b"
    r"|\b(?:add|save|store|keep|put|note|remember)\b.*\bmemor(?:y|ies)\b"
)
# The user asked whether something should be saved, without saying what.
_ASKED_TO_SAVE = re.compile(
    r"\b(?:add|sav|stor|keep|kept|put|note|noting|remember)\w*\b.*\bmemor(?:y|ies)\b"
    r"|\b(?:remember|save)\s+(?:this|that|it)\s*(?:$|[?.!,])"
)
_OFFER = re.compile(
    r"\b(?:want|like|shall|should|can|may)\b.*"
    r"(?:\bremember(?:ed)?\b|\bmemor(?:y|ies)\b|\bsave\s+(?:this|that|it)\b)"
)
_TODO = re.compile(r"\bto-?dos?\b|\blist\b|\bremind")

_ASK_WORDS = re.compile(
    r"^(?:(?:please|pls|hey|ok|okay|and|also|can you|could you)[\s,]+)*"
    r"(?:remember|save|note|keep in mind|don't forget)\b(?:\s+that\b)?[\s:,]*",
    re.IGNORECASE,
)
_LITTLE_WORDS = "i i'm im my me is are am the a an that and to of in on it's its"
_SMALL_WORDS = frozenset(_LITTLE_WORDS.split())

_SAVES = r"\b(?:add|sav|stor|keep|put|writ|commit)\w*\b.*\bmemor(?:y|ies)\b"
_DENIES = (
    re.compile(rf"{CANNOT}.*{_SAVES}"),
    re.compile(rf"{CANNOT}\s+(?:yet\s+)?remember(?:ing)?\s+(?:things?|anything|that|this|it)\b"),
    re.compile(r"\b(?:memor(?:y|ies)|remember(?:ing)?)\b.*\bcoming soon\b"),
)
_ABOUT_SAVING = re.compile(r"\b(?:memor(?:y|ies)|remember|save)\b")


def _flat(text: str) -> str:
    return text.replace("\u2019", "'").lower()


def _go_ahead(text: str) -> frozenset[str]:
    """The words of a message that only says to go ahead ("yes, save it"). Else empty."""
    words = words_of(text)
    if not 0 < len(words) <= GO_AHEAD_WORDS or _NOT_SAVING.search(" ".join(words)):
        return frozenset()
    found = frozenset(words)
    return found if found <= _GO_AHEAD else frozenset()


def _offered(reply: str) -> bool:
    """Whether the reply ends by asking if (or what) it should remember."""
    text = _flat(reply).rstrip()
    if not text.endswith("?"):
        return False
    question = [s for s in SENTENCE.split(text) if s.strip()][-1]
    return _OFFER.search(question) is not None and _TODO.search(question) is None


def save_target(text: str, earlier: Sequence[Turn]) -> Turn | None:
    """The message to save when ``text`` only points at it: "yes" to the buddy's offer, "get it
    done" after asking about memory, "remember that". None: an ordinary message."""
    words = _go_ahead(text)
    users = [t for t in earlier if t["role"] == "user"]
    if not words or not users:
        return None
    reply = earlier[-1]["text"] if earlier[-1]["role"] == "buddy" else ""
    names_it = _NAMES_IT.search(" ".join(words_of(text))) is not None
    agrees = bool(words & (_YES | _DO | _SAVE)) and _offered(reply)
    insists = (
        bool(words & (_DO | _SAVE))
        and _ASKED_TO_SAVE.search(_flat(users[-1]["text"])) is not None
        and "?" not in reply  # else it answers that question
    )
    if not (names_it or agrees or insists):
        return None
    for turn in reversed(users[-LOOK_BACK:]):
        said = turn["text"].strip()
        points = _go_ahead(said) or _ASKED_TO_SAVE.search(_flat(said))
        if len(said) >= MIN_CHARS and not said.startswith("/") and not points:
            return turn
    return None


def already_known(text: str, hits: Sequence[Recalled]) -> list[str]:
    """The stored memory that already says what the user asked to remember, best match first.

    Extraction leaves out what is stored already, so finding nothing new often means this."""
    fact = _ASK_WORDS.sub("", text.strip().replace("\u2019", "'"))
    fact = re.sub(r"\bI\b", "i", fact[:1].lower() + fact[1:])
    wanted = {w for w in words_of(fact) if w not in _SMALL_WORDS}
    if not wanted:
        return []
    for hit in sorted(hits, key=lambda h: h.cos or 0.0, reverse=True):
        same = (hit.cos or 0.0) >= KNOWN_COS or wanted <= set(words_of(hit.content))
        if same and not adds_details(fact, hit.content):
            return [hit.content]
    return []


def known_reply(contents: Sequence[str]) -> str:
    return f'I already have that saved: "{" ".join(contents[0].split())}".'


def about_saving(text: str) -> bool:
    return _ABOUT_SAVING.search(_flat(text)) is not None


def denies_memory(reply: str) -> bool:
    """Whether the reply says the buddy has no memory. It has one."""
    return any(p.search(s) for s in SENTENCE.split(_flat(reply)) for p in _DENIES)
