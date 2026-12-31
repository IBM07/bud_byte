"""The icon next to the clock: how BudByte is doing, pause, and a notice for every action."""

from __future__ import annotations

import sys

if sys.platform != "win32":
    raise ImportError("this part of BudByte runs on Windows only")

from collections.abc import Callable
from typing import Any

import pystray
from PIL import Image, ImageDraw

from budbyte_daemon import words
from budbyte_daemon.engine import Engine, Status

GREEN, AMBER, GREY = "#1D5E52", "#A86A00", "#7A857F"
_HIGHLIGHT = "#DDF07E"


def mark(size: int, colour: str = GREEN) -> Image.Image:
    """The BudByte speech bubble, as in the web app's logo (32 units wide)."""
    k = 8
    image = Image.new("RGBA", (32 * k, 32 * k))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((2 * k, 4 * k, 30 * k, 25 * k), radius=4 * k, fill=colour)
    draw.polygon([(6.2 * k, 24 * k), (6.2 * k, 30 * k), (14.5 * k, 24 * k)], fill=colour)
    draw.rounded_rectangle((5.5 * k, 13 * k, 26.5 * k, 18 * k), radius=2.5 * k, fill=_HIGHLIGHT)
    image.thumbnail((size, size), Image.Resampling.LANCZOS)
    return image


def colour(status: Status) -> str:
    if status.paused or status.state == "outdated":
        return AMBER
    return GREEN if status.state == "online" else GREY


class Tray:
    """Its menu runs in a thread of its own, so every click goes through ``soon``."""

    def __init__(
        self,
        engine: Engine,
        *,
        soon: Callable[[Callable[[], None]], None],
        show: Callable[[], None],
        close: Callable[[], None],
    ) -> None:
        def click(what: Callable[[], None]) -> Callable[[], None]:
            return lambda: soon(what)

        def paused(_item: Any) -> bool:
            return engine.config.paused

        def headline(_item: Any) -> str:
            return words.headline(engine.status)

        item, menu = pystray.MenuItem, pystray.Menu
        self._engine = engine
        self._icon: Any = pystray.Icon(
            "BudByte",
            mark(64, colour(engine.status)),
            "BudByte",
            menu(
                item(headline, None, enabled=False),
                menu.SEPARATOR,
                item("Open BudByte", click(show), default=True),
                item(
                    "Paused",
                    click(lambda: engine.set_paused(not engine.config.paused)),
                    checked=paused,
                ),
                menu.SEPARATOR,
                item("Quit", click(close)),
            ),
        )

    def start(self) -> None:
        self._icon.run_detached()

    def refresh(self, status: Status) -> None:
        self._icon.icon = mark(64, colour(status))
        self._icon.title = f"BudByte: {words.headline(status)}"
        self._icon.update_menu()

    def notice(self, text: str) -> None:
        self._icon.notify(text, "BudByte")

    def stop(self) -> None:
        self._icon.stop()
