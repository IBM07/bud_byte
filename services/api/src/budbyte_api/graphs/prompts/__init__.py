"""Prompt files and their version hash (the gateway cache and traces key on it)."""

from __future__ import annotations

import hashlib
import re
from functools import cache
from pathlib import Path

PROMPTS_DIR = Path(__file__).parent
_SECTION = re.compile(r"^## @(\w+)\s*$", re.MULTILINE)


@cache
def _bytes(name: str) -> bytes:
    # Normalise line endings: a Windows checkout (CRLF) must produce the same prompt, version
    # and eval-cassette digests as CI (LF).
    raw = (PROMPTS_DIR / f"{name}.md").read_bytes()
    return raw.replace(b"\r\n", b"\n")


def prompt_version(name: str) -> str:
    """sha256 of the prompt file bytes (LF-normalised), first 12 hex chars."""
    return hashlib.sha256(_bytes(name)).hexdigest()[:12]


def load_prompt(name: str) -> str:
    return _bytes(name).decode("utf-8")


def split_sections(text: str) -> tuple[str, dict[str, str]]:
    """Split `## @name` sections off the base prompt."""
    matches = list(_SECTION.finditer(text))
    if not matches:
        return text.strip(), {}
    base = text[: matches[0].start()].strip()
    sections: dict[str, str] = {}
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        sections[m.group(1)] = text[m.end() : end].strip()
    return base, sections
