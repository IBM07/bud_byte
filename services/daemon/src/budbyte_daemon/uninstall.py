"""What the uninstaller asks for: this PC forgets its key, its owner and its lists."""

from __future__ import annotations

import contextlib
from pathlib import Path

from budbyte_daemon.keys import Keys
from budbyte_daemon.pairing import IdentityStore

# By name, never the whole folder: whatever else is in there is not ours to delete.
_OURS = ("identity.json*", "config*.json*", "journal.db*", "budbyte.log*")


def forget(folder: Path, keys: Keys) -> None:
    identity = IdentityStore(folder).load()
    if identity is not None:
        keys.delete(identity.device_id)
    for pattern in _OURS:
        for file in folder.glob(pattern):
            file.unlink(missing_ok=True)
    with contextlib.suppress(OSError):  # not there, or not empty
        folder.rmdir()
