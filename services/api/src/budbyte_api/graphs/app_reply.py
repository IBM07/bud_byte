"""Answers about the app itself, written by code, not by a model.

Live (issue 32), the model said that exporting is "coming soon" although it exists. These
replies only say where to do it: a sentence in the chat never exports or deletes anything."""

from __future__ import annotations

import re

EXPORT_WEB = (
    "You can download everything I keep about you: open Settings, go to Your data and tap "
    '"Export my data". On Telegram, send /export.'
)
EXPORT_TELEGRAM = (
    "Send /export and I'll send you a file with everything I keep about you. "
    "On the website it's in Settings, under Your data."
)
DELETE_WEB = (
    "Nothing is deleted yet. To delete your account and everything in it, open Settings, go to "
    'Your data and tap "Delete account". You can export a copy there first.'
)
DELETE_TELEGRAM = (
    "Nothing is deleted yet. To delete your account and everything in it, send /deleteaccount "
    "and I'll ask you to confirm. For a copy first, send /export."
)

# Under these the website shows a button to that part of Settings (routes/chat.py).
ABOUT_YOUR_DATA = frozenset({EXPORT_WEB, DELETE_WEB})

# Commands of the Telegram bot, typed on the web.
_WEB_COMMANDS = {
    "/export": EXPORT_WEB,
    "/deleteaccount": DELETE_WEB,
    "/where": "Here on the website, where you left off is on the Today page.",
    "/todos": "Here on the website, your list is on the To-dos page.",
    "/profile": "Here on the website, your profile is on the Memory page.",
    "/forget": (
        "Here on the website, you can forget things on the Memory page. "
        'Or tell me in words, like "forget my locker number".'
    ),
    "/nudges": "Here on the website, you can change or pause nudges in Settings, under Nudges.",
    "/pair": "Here on the website, you can connect a PC in Settings, under Devices.",
    "/pc": "Here on the website, your PCs are in Settings, under Devices.",
    "/timezone": (
        "The website takes your time zone from your browser. "
        "To set it to a city yourself, send /timezone and the city on Telegram."
    ),
}

# The whole message must be the request, so "remind me to export my data" and "don't delete my
# account" stay ordinary messages.
_BEFORE = (
    r"(?:(?:hey|hi|hello|ok|okay|please|pls|buddy|budbyte|so|and|now)\s+)*"
    r"(?:(?:how|where)\s+(?:do|can|could|would|should)\s+i\s+|how\s+to\s+"
    r"|(?:can|could|may)\s+(?:i|you)\s+|(?:will|would)\s+you\s+"
    r"|(?:i\s+(?:want|need|would\s+like|wanna)|i'd\s+like)\s+(?:you\s+)?(?:to\s+)?|let\s+me\s+)?"
    r"(?:please\s+)?"
)
_AFTER = r"(?:\s+(?:please|pls|now|for\s+me|thanks|thank\s+you|buddy|budbyte|here))*"
_MY_DATA = r"(?:all\s+)?(?:of\s+)?my\s+(?:budbyte\s+)?(?:own\s+)?(?:account\s+)?data"
_EXPORT = re.compile(
    rf"{_BEFORE}(?:(?:export|download)\s+|(?:get|have|send\s+me)\s+(?:a\s+)?(?:copy|export)\s+of\s+)"
    rf"{_MY_DATA}{_AFTER}"
)
_DELETE = re.compile(
    rf"{_BEFORE}(?:delete|remove|close|erase)\s+"
    rf"(?:my\s+(?:budbyte\s+|whole\s+|entire\s+)*account|{_MY_DATA}){_AFTER}"
)
_NOT_WORDS = re.compile(r"[^\w\s']+")


def app_reply(text: str, channel: str) -> str | None:
    """What to say to a question about the app itself. None: an ordinary message."""
    telegram = channel == "telegram"
    if text.lstrip().startswith("/"):  # the bot answers its own commands before the chat does
        return None if telegram else _WEB_COMMANDS.get(text.split()[0].lower())
    words = " ".join(_NOT_WORDS.sub(" ", text.replace("\u2019", "'").lower()).split())
    if _EXPORT.fullmatch(words):
        return EXPORT_TELEGRAM if telegram else EXPORT_WEB
    if _DELETE.fullmatch(words):
        return DELETE_TELEGRAM if telegram else DELETE_WEB
    return None
