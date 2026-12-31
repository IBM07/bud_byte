"""Find a file by name in the allowed folders. Names only: nothing is opened."""

from __future__ import annotations

import os
import time
import unicodedata
from collections.abc import Callable, Mapping
from pathlib import Path

from budbyte_daemon.policy import inside, looks_secret
from budbyte_protocol.messages import FoundFile, FoundFiles

MATCHES = 5
SECONDS = 10.0


def _plain(text: str) -> str:
    """The same letters however they were typed or stored."""
    return unicodedata.normalize("NFKC", text).casefold()


def find(
    query: str, folders: Mapping[str, Path], *, clock: Callable[[], float] = time.monotonic
) -> FoundFiles:
    """Files whose name has every word of ``query``. ``more``: it stopped early."""
    words = _plain(query).split()
    if not words:
        return FoundFiles()
    end = clock() + SECONDS
    found: list[FoundFile] = []
    unread: list[str] = []
    for label, root in folders.items():

        def missed(_: OSError, label: str = label) -> None:
            if label not in unread:
                unread.append(label)

        for here, inner, names in os.walk(root, onerror=missed):  # never follows links or junctions
            if clock() >= end:
                return FoundFiles(files=found, more=True, unread=unread)
            inner[:] = sorted(d for d in inner if not looks_secret(Path(here, d, "x")))
            for name in sorted(names):
                if clock() >= end:
                    return FoundFiles(files=found, more=True, unread=unread)
                path = Path(here, name)
                plain = _plain(name)
                if not all(word in plain for word in words):
                    continue
                if looks_secret(path) or not inside(path, [root]):
                    continue
                if len(found) == MATCHES:
                    return FoundFiles(files=found, more=True, unread=unread)
                found.append(FoundFile(name=name, folder=label))
    return FoundFiles(files=found, unread=unread)
