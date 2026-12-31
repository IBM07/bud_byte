"""What this PC was told to do and how it ended, in a small database here. It is why an order
never runs twice, and how a result still arrives after a lost connection or a crash."""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID

from budbyte_protocol.messages import Result

# A result that was sent may still have been lost with the line, so it is repeated on every
# connection for this long. The server ignores what it knows.
REPEAT_FOR = timedelta(minutes=10)
KEEP_FOR = timedelta(days=30)  # orders are valid for a minute, so old ids can't come back

_TABLE = """CREATE TABLE IF NOT EXISTS orders (
    id TEXT PRIMARY KEY, kind TEXT NOT NULL, begun REAL NOT NULL,
    result TEXT, finished REAL, sent INTEGER NOT NULL DEFAULT 0)"""


@dataclass(frozen=True, slots=True)
class Entry:
    kind: str
    code: str | None  # None while it runs
    at: datetime


class Journal:
    def __init__(self, path: Path, *, now: Callable[[], datetime]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._now = now
        self._lock = threading.Lock()  # actions run in a thread, the connection in another
        self._db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._db.execute(_TABLE)
        self._do("DELETE FROM orders WHERE begun < ?", (now() - KEEP_FOR).timestamp())
        for (order_id,) in self._do("SELECT id FROM orders WHERE result IS NULL"):
            # The program stopped in the middle of this one.
            self.finish(Result(order_id=UUID(order_id), ok=False, code="unknown"))

    def _do(self, sql: str, *values: Any) -> list[Any]:
        with self._lock:
            return self._db.execute(sql, values).fetchall()

    def close(self) -> None:
        with self._lock:
            self._db.close()

    def begin(self, order_id: UUID, kind: str) -> bool:
        """Written down before anything happens. False: seen before, don't run it."""
        sql = "INSERT OR IGNORE INTO orders (id, kind, begun) VALUES (?, ?, ?) RETURNING id"
        return bool(self._do(sql, str(order_id), kind, self._now().timestamp()))

    def finish(self, result: Result) -> None:
        sql = "UPDATE orders SET result = ?, finished = ? WHERE id = ? AND result IS NULL"
        self._do(sql, result.model_dump_json(), self._now().timestamp(), str(result.order_id))

    def forget(self) -> None:
        """Whoever pairs this PC next gets nothing from the last owner. An old order can't run
        again: it names the old PC id."""
        self._do("DELETE FROM orders")

    def reported(self, order_id: UUID) -> None:
        self._do("UPDATE orders SET sent = 1 WHERE id = ?", str(order_id))

    def unsent(self) -> list[Result]:
        sql = "SELECT result FROM orders WHERE result IS NOT NULL AND sent = 0 ORDER BY finished"
        return [Result.model_validate_json(r) for (r,) in self._do(sql)]

    def to_report(self) -> list[Result]:
        """For a new connection: everything the server may have missed."""
        sql = """SELECT result FROM orders
            WHERE result IS NOT NULL AND (sent = 0 OR finished > ?) ORDER BY finished"""
        recent = (self._now() - REPEAT_FOR).timestamp()
        return [Result.model_validate_json(r) for (r,) in self._do(sql, recent)]

    def recent(self, limit: int = 20) -> list[Entry]:
        rows = self._do("SELECT kind, result, begun FROM orders ORDER BY begun DESC LIMIT ?", limit)
        zone = self._now().tzinfo
        return [
            Entry(
                kind,
                Result.model_validate_json(result).code if result else None,
                datetime.fromtimestamp(begun, zone),
            )
            for kind, result, begun in rows
        ]
