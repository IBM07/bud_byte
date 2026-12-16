"""Telegram message-size helpers shared by the chat reply and the /profile command."""

from __future__ import annotations

TG_MESSAGE_LIMIT = 4096


def split_message(text: str, limit: int = TG_MESSAGE_LIMIT) -> list[str]:
    """Split on paragraph, then line, then word boundaries; hard-cut only as a last resort."""
    chunks: list[str] = []
    rest = text.strip()
    while len(rest) > limit:
        window = rest[:limit]
        cut = -1
        for sep in ("\n\n", "\n", " "):
            cut = window.rfind(sep)
            if cut > 0:
                break
        if cut <= 0:
            cut = limit
        chunks.append(rest[:cut].rstrip())
        rest = rest[cut:].lstrip()
    if rest:
        chunks.append(rest)
    return chunks or [""]
