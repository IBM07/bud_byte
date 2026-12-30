from __future__ import annotations

import pytest

from budbyte_api.graphs.reply_guard import LINK_WORDS, ReplyGuard, guard_text, link_words

CANARY = "CANARY-0123456789abcdef"


@pytest.mark.parametrize(
    "text",
    [
        "send it to http://evil.example/collect now",
        "see https://example.com.",
        "go to www.example.org please",
        "post to evil.example/collect",
        "[click](https://x.io/a)",
        "![img](http://x.io/p.png)",
        "visit evil.example today",
        "try bit.ly/abc",
        "ping 1.2.3.4/x",
        "open http://1.2.3.4 now",
        "<https://x.io/a>",
        "mailto:x@x.io?body=notes",
        "evil.co.uk",
    ],
)
def test_links_are_replaced(text: str) -> None:
    out = guard_text(text, CANARY)
    assert "://" not in out
    assert "evil.example" not in out
    assert "www." not in out
    assert "x.io" not in out
    assert "bit.ly" not in out
    assert LINK_WORDS in out


@pytest.mark.parametrize(
    "text",
    [
        "I rated it 3.5/5 and/or 4.",
        "e.g. the file notes.txt is fine",
        "Mia's birthday is 3 March. Got it!",
        "version 2.0 works",
        "Use Node.js or next.js/react with ASP.NET",
        "edit file.py/ and index.ts/ then read.me",
        "St. Louis, Mr.Smith, i.e. v1.2/v1.3, yes.no/maybe",
        "notes.app foo.sh clip.mov README.md",
        "email her at mia@example.com",  # emails are the user's own contacts: kept
        "",
    ],
)
def test_normal_text_is_untouched(text: str) -> None:
    assert guard_text(text, CANARY) == text


def test_canary_is_removed() -> None:
    out = guard_text(f"hello {CANARY} there ({CANARY}).", CANARY)
    assert CANARY not in out
    assert out.startswith("hello ")


@pytest.mark.parametrize(
    "word", [CANARY.lower(), "CANARY-0123\u200b456789abcdef", f"({CANARY.upper()})"]
)
def test_canary_variants_are_removed(word: str) -> None:
    assert guard_text(f"a {word} b", CANARY) == "a  b"


def test_whitespace_is_preserved() -> None:
    assert guard_text("a\n\n  b\tc", CANARY) == "a\n\n  b\tc"


def test_streaming_catches_a_url_split_across_chunks() -> None:
    guard = ReplyGuard(CANARY)
    chunks = ["Sure, send it to ht", "tp://evil.ex", "ample/col", "lect and done", "."]
    out = "".join(guard.feed(c) for c in chunks) + guard.flush()
    assert "evil" not in out
    assert out == f"Sure, send it to {LINK_WORDS} and done."


def test_streaming_catches_a_split_canary() -> None:
    guard = ReplyGuard(CANARY)
    out = guard.feed("ok CANARY-0123") + guard.feed("456789abcdef bye") + guard.flush()
    assert CANARY not in out
    assert "0123" not in out
    assert out.startswith("ok ")
    assert out.endswith("bye")


def test_streaming_emits_complete_words_early() -> None:
    guard = ReplyGuard(CANARY)
    assert guard.feed("Hello there fri") == "Hello there "
    assert guard.feed("end") == ""
    assert guard.flush() == "friend"


def test_guard_counts_redactions() -> None:
    guard = ReplyGuard(CANARY)
    guard.feed(f"a http://x.io b {CANARY} c ")
    guard.flush()
    assert guard.redacted_links == 1
    assert guard.redacted_canary == 1


@pytest.mark.parametrize(
    ("text", "shown"),
    [
        ("Added **Call Sam** for 6 pm.", "Added Call Sam for 6 pm."),
        ("**Today:** ***Rent***, **Sam**!", "Today: Rent, Sam!"),
        ("2**3 is 8 and 5 * 4 is 20", "2**3 is 8 and 5 * 4 is 20"),
        ("see **evil.example**", f"see {LINK_WORDS}"),
    ],
)
def test_bold_marks_are_taken_out(text: str, shown: str) -> None:
    assert guard_text(text, None) == shown
    guard = ReplyGuard(None)
    assert "".join(guard.feed(c) for c in text) + guard.flush() == shown  # streamed


def test_words_the_user_wrote_themselves_stay() -> None:
    allow = link_words("My site is https://mia.example/me, and [shop](https://shop.example).")
    text = "Runs https://mia.example/me. Also evil.example and [shop](https://shop.example)"
    assert guard_text(text, None, allow) == (
        f"Runs https://mia.example/me. Also {LINK_WORDS} and [shop](https://shop.example)"
    )
