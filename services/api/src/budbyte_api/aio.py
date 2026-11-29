"""Event-loop entry point for every CLI command.

psycopg's async mode (LangGraph's Postgres checkpointer) cannot run on Windows' default
ProactorEventLoop: its pool silently retries until it times out. Production is Linux, but
local development on Windows must work too, so every entrypoint runs through ``run``.
"""

from __future__ import annotations

import asyncio
import sys
from collections.abc import Callable, Coroutine
from typing import Any


def loop_factory() -> Callable[[], asyncio.AbstractEventLoop] | None:
    return asyncio.SelectorEventLoop if sys.platform == "win32" else None


def run[T](coro: Coroutine[Any, Any, T]) -> T:
    return asyncio.run(coro, loop_factory=loop_factory())
