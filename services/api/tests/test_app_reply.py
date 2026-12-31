"""Questions about the app itself that code answers: export, delete account, Telegram commands
typed on the web (live issue 32)."""

from __future__ import annotations

import pytest

from budbyte_api.graphs.app_reply import app_reply
from budbyte_api.graphs.reply_guard import ReplyGuard

EXPORT = [
    "export my data",
    "Export my data please!",
    "how do I export my data?",
    "can you export all my data",
    "I want to download my data",
    "hey buddy, can I get a copy of my data?",
    "where can i download all of my data",
]
DELETE = [
    "delete my account please",
    "how do I delete my account?",
    "I want to delete my BudByte account",
    "please close my account",
    "can you delete all my data",
]
NOT_ABOUT_THE_APP = [
    "remind me to export my data",
    "don't delete my account",
    "do not export my data",
    "delete my account at the gym",
    "I exported my data yesterday",
    "should I delete my Instagram account?",
    "delete my milk to-do",
    "forget my locker number",
    "export my data and remind me to call Sam",
    "hello",
    "",
]


@pytest.mark.parametrize("text", EXPORT)
def test_export_in_words(text: str) -> None:
    web = app_reply(text, "web")
    assert web is not None
    assert "Settings" in web
    assert "Your data" in web
    telegram = app_reply(text, "telegram")
    assert telegram is not None
    assert "/export" in telegram


@pytest.mark.parametrize("text", [*DELETE, "delete my account"])
def test_delete_in_words(text: str) -> None:
    web = app_reply(text, "web")
    assert web is not None
    assert "Settings" in web
    assert "nothing" in web.lower()  # the sentence itself deletes nothing, and we say so
    telegram = app_reply(text, "telegram")
    assert telegram is not None
    assert "/deleteaccount" in telegram


@pytest.mark.parametrize("text", NOT_ABOUT_THE_APP)
@pytest.mark.parametrize("channel", ["web", "telegram"])
def test_everything_else_goes_to_the_buddy(text: str, channel: str) -> None:
    assert app_reply(text, channel) is None


@pytest.mark.parametrize(
    ("text", "place"),
    [
        ("/export", "Your data"),
        ("/Export now", "Your data"),
        ("/deleteaccount", "Your data"),
        ("/where", "Today"),
        ("/todos milk", "To-dos"),
        ("/profile", "Memory"),
        ("/forget", "Memory"),
        ("/nudges", "Nudges"),
        ("/timezone Dubai", "Telegram"),
        ("/pair ABCD-EFGH", "Devices"),
        ("/pc", "Devices"),
    ],
)
def test_telegram_commands_typed_on_the_web(text: str, place: str) -> None:
    reply = app_reply(text, "web")
    assert reply is not None
    assert place in reply


def test_other_slash_words_are_ordinary_messages() -> None:
    assert app_reply("/shrug", "web") is None
    assert app_reply("/exporting is fun", "web") is None
    assert app_reply("/where", "telegram") is None  # the bot itself answers these


def test_the_reply_guard_leaves_our_words_alone() -> None:
    for text, channel in (("/export", "web"), ("export my data", "telegram")):
        reply = app_reply(text, channel)
        assert reply is not None
        guard = ReplyGuard("CANARY")
        assert guard.feed(reply) + guard.flush() == reply
