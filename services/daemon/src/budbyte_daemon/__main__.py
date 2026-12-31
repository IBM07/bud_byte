"""Start BudByte on this PC: the engine in one thread, the icon in another, the window here."""

from __future__ import annotations

import sys

if sys.platform != "win32":
    raise ImportError("this part of BudByte runs on Windows only")

import asyncio
import logging
import os
import threading
import tkinter as tk
from collections.abc import Callable
from logging.handlers import RotatingFileHandler
from pathlib import Path
from queue import Empty, SimpleQueue

from budbyte_daemon.engine import Engine, Status
from budbyte_daemon.tray import Tray
from budbyte_daemon.uninstall import forget
from budbyte_daemon.window import Window
from budbyte_daemon.windows import (
    WindowsKeys,
    WindowsMachine,
    first_one,
    sharp_text,
    start_at_login,
    stop_running,
)

SERVER = "https://budbyte-api.onrender.com"

log = logging.getLogger("budbyte_daemon")


def _write_log(folder: Path) -> None:
    """Kinds of errors only. Never a file name, a site, a code or a key."""
    folder.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(
        folder / "budbyte.log", maxBytes=500_000, backupCount=1, encoding="utf-8"
    )
    logging.basicConfig(
        level=logging.INFO, handlers=[handler], format="%(asctime)s %(levelname)s %(message)s"
    )
    for chatty in ("httpx", "httpcore", "websockets", "PIL", "comtypes"):
        logging.getLogger(chatty).setLevel(logging.WARNING)


def main() -> None:
    home = os.environ.get("BUDBYTE_HOME")
    folder = Path(home) if home else Path(os.environ["LOCALAPPDATA"]) / "BudByte"
    if {"--quit", "--forget"} & set(sys.argv[1:]):  # the installer and the uninstaller
        stopped = stop_running()
        if "--forget" in sys.argv[1:]:
            forget(folder, WindowsKeys())
            start_at_login(False)
        sys.exit(0 if stopped else 1)
    calls: SimpleQueue[Callable[[], None]] = SimpleQueue()  # tkinter belongs to this thread only
    if not first_one(lambda: calls.put(lambda: window.show()), lambda: calls.put(lambda: close())):
        return
    _write_log(folder)
    sharp_text()

    root = tk.Tk()
    root.withdraw()

    def window_failed(kind: type[BaseException], *_: object) -> None:
        log.error("window: %s", kind.__name__)

    root.report_callback_exception = window_failed

    def changed(status: Status) -> None:
        tray.refresh(status)
        window.refresh()

    def notice(text: str) -> None:
        tray.notice(text)
        window.refresh()

    engine = Engine(
        folder,
        WindowsKeys(),
        WindowsMachine(),
        server=os.environ.get("BUDBYTE_SERVER", SERVER),
        on_change=lambda status: calls.put(lambda: changed(status)),
        on_notice=lambda text: calls.put(lambda: notice(text)),
    )
    window = Window(root, engine, soon=calls.put)
    working = threading.Thread(target=lambda: asyncio.run(engine.run()), name="engine")

    def close() -> None:
        engine.quit()
        tray.stop()
        root.quit()

    tray = Tray(engine, soon=calls.put, show=window.show, close=close)

    def take_calls() -> None:
        try:
            while True:
                call = calls.get_nowait()
                try:
                    call()
                except Exception as exc:  # one bad click must not end the program
                    log.error("call: %s", type(exc).__name__)
        except Empty:
            root.after(100, take_calls)

    working.start()
    tray.start()
    if "--quiet" not in sys.argv[1:]:
        window.show()
    take_calls()
    root.mainloop()
    working.join(timeout=10)


if __name__ == "__main__":
    main()
