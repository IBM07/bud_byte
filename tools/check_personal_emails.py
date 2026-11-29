"""Fail when a tracked file contains a personal email address (the repo is public).

Usage: `python -m tools.check_personal_emails` (scans `git ls-files`) or pass file paths.
Run by `just lint` locally and by CI, so a slip is caught before it is pushed.
"""

import re
import subprocess
import sys
from pathlib import Path

# Consumer mail providers: addresses there belong to people. Company and bot
# addresses (noreply@..., name@vendor.com) are not personal data we need to hide.
_PERSONAL = re.compile(
    r"\b[a-z0-9][a-z0-9._%+-]*@"
    r"(?:gmail|googlemail|hotmail|outlook|live|msn|yahoo|ymail|icloud|me|aol|"
    r"proton|protonmail|pm|gmx|zoho|yandex|rediffmail)"
    r"\.(?:com|me|in|net|de|ch|co\.uk|co\.in)\b",
    re.IGNORECASE,
)
# Obvious placeholders used in docs and examples.
_EXAMPLE_LOCAL_PARTS = {
    "someone",
    "somebody",
    "user",
    "username",
    "you",
    "yourname",
    "your.name",
    "name",
    "example",
    "test",
    "foo",
    "bar",
    "jane",
    "john",
    "me",
}


def find_personal_emails(text: str) -> list[str]:
    return [
        m.group(0)
        for m in _PERSONAL.finditer(text)
        if m.group(0).split("@", 1)[0].lower() not in _EXAMPLE_LOCAL_PARTS
    ]


def _tracked_files() -> list[str]:
    out = subprocess.run(
        ["git", "ls-files"],  # noqa: S607 - git on PATH is a dev/CI prerequisite
        check=True,
        capture_output=True,
        text=True,
    )
    return out.stdout.splitlines()


def main(paths: list[str] | None = None) -> int:
    hits: list[str] = []
    for name in paths if paths is not None else _tracked_files():
        try:
            text = Path(name).read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue  # binary or unreadable: nothing to check
        hits += [f"{name}: {email}" for email in find_personal_emails(text)]
    for hit in hits:
        print(f"personal email address in a public repo: {hit}", file=sys.stderr)
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:] or None))
