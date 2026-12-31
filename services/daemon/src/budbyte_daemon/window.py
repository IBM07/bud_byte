"""The settings window: pair this PC, choose what BudByte may use, see what it did."""

from __future__ import annotations

import sys

if sys.platform != "win32":
    raise ImportError("this part of BudByte runs on Windows only")

import os
import platform
import tkinter as tk
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Any, Literal

from PIL import ImageTk

from budbyte_daemon import words
from budbyte_daemon.config import Config, SettingError, add_app, add_folder, add_site, remove
from budbyte_daemon.engine import Engine
from budbyte_daemon.tray import colour, mark
from budbyte_daemon.windows import dark_mode, dark_title_bar, start_at_login, starts_at_login

Tab = Literal["allowed", "recent", "pc"]
Lists = Literal["folders", "apps", "sites"]

FONT = "Segoe UI"
TABS: tuple[tuple[Tab, str], ...] = (
    ("allowed", "Allowed"),
    ("recent", "Recent"),
    ("pc", "This PC"),
)


@dataclass(frozen=True, slots=True)
class Colours:
    bg: str
    surface: str
    text: str
    muted: str
    primary: str
    on_primary: str
    line: str
    warning: str


LIGHT = Colours(
    "#F2F4F0", "#FBFCFA", "#17201C", "#59655F", "#1D5E52", "#FFFFFF", "#D5DBD3", "#8A5A00"
)
DARK = Colours(
    "#0E1412", "#17201D", "#E9EEEA", "#9BA8A1", "#7CC4B3", "#0E1412", "#2B3733", "#E5B45A"
)


class Window:
    def __init__(
        self, root: tk.Tk, engine: Engine, *, soon: Callable[[Callable[[], None]], None]
    ) -> None:
        self._root = root
        self._engine = engine
        self._soon = soon
        self._scale = root.winfo_fpixels("1i") / 96
        self._c = LIGHT
        self._tab: Tab = "allowed"
        self._code: tuple[str, str] | None = None
        self._problem: str | None = None  # why the last change to a list failed
        self._pc_name = tk.StringVar(root, platform.node()[:60] or "My PC")
        self._site = tk.StringVar(root)
        self._icons: list[Any] = []  # tkinter forgets pictures nobody holds
        self._drawn: object = None
        root.title("BudByte")
        root.protocol("WM_DELETE_WINDOW", root.withdraw)
        root.bind("<Escape>", lambda _: root.withdraw())
        root.minsize(self._px(420), self._px(480))
        root.geometry(f"{self._px(480)}x{self._px(640)}")

    # --- called from outside ---

    def show(self) -> None:
        self._c = DARK if dark_mode() else LIGHT
        self._drawn = None
        self._style_scrollbar()
        self._root.deiconify()
        self.refresh()
        self._root.update_idletasks()
        dark_title_bar(self._root.winfo_id(), self._c is DARK)
        root: Any = self._root
        root.attributes("-topmost", True)  # in front once, not for ever
        root.attributes("-topmost", False)
        self._root.focus_force()

    def refresh(self) -> None:
        if self._root.state() == "withdrawn":
            return
        engine = self._engine
        if engine.status.state != "pairing":
            self._code = None
        recent = engine.journal.recent()
        now = (engine.status, engine.config, recent, self._tab, self._code, self._problem)
        if now != self._drawn:  # redrawing takes the focus away, so only when it's needed
            self._drawn = now
            self._draw()

    # --- drawing ---

    def _px(self, n: float) -> int:
        return round(n * self._scale)

    def _style_scrollbar(self) -> None:
        style: Any = ttk.Style(self._root)
        style.theme_use("clam")  # the Windows one can't be dark
        c = self._c
        name = "Vertical.TScrollbar"
        style.layout(
            name,
            [("Vertical.Scrollbar.trough", {"sticky": "ns", "children": [
                ("Vertical.Scrollbar.thumb", {"expand": "1", "sticky": "nswe"})]})],
        )  # fmt: skip
        plain = {"troughcolor": c.bg, "bordercolor": c.bg, "lightcolor": c.muted}
        style.configure(name, background=c.muted, darkcolor=c.muted, width=self._px(8), **plain)
        style.map(name, background=[("active", c.text)])

    def _draw(self) -> None:
        for child in self._root.winfo_children():
            child.destroy()
        self._icons.clear()
        self._root.configure(bg=self._c.bg)
        page = tk.Frame(self._root, bg=self._c.bg, padx=self._px(24), pady=self._px(20))
        page.pack(fill="both", expand=True)
        self._header(page)
        status = self._engine.status
        if status.state == "pairing":
            self._pairing(page)
        elif status.owner is None:
            self._unpaired(page)
        else:
            self._tabs(page)
            {"allowed": self._allowed, "recent": self._recent, "pc": self._pc}[self._tab](page)

    def _header(self, page: tk.Frame) -> None:
        status = self._engine.status
        icon = ImageTk.PhotoImage(mark(self._px(36), colour(status)), master=self._root)
        self._icons.append(icon)
        self._root.iconphoto(False, str(icon))
        row = self._row(page)
        tk.Label(row, image=str(icon), bg=self._c.bg).pack(side="left")
        words_ = tk.Frame(row, bg=self._c.bg, padx=self._px(12))
        words_.pack(side="left", fill="x", expand=True)
        self._text(words_, "BudByte", size=14, bold=True)
        self._text(words_, words.headline(status), colour=self._c.muted)
        if status.owner is not None:
            paused = self._engine.config.paused
            self._button(
                row,
                "Resume" if paused else "Pause",
                lambda: self._engine.set_paused(not paused),
                strong=paused,
            ).pack(side="right")

    def _unpaired(self, page: tk.Frame) -> None:
        self._text(page, "Connect this PC", size=16, bold=True, above=28)
        self._text(
            page,
            "Then you can lock it, find files and open things from Telegram. "
            "BudByte asks you first, and can only use what you allow here.",
            colour=self._c.muted,
            above=4,
        )
        self._text(page, "Name of this PC", bold=True, above=20)
        name = self._entry(page, self._pc_name)
        name.pack(fill="x", ipady=self._px(5), pady=(self._px(6), self._px(14)))
        name.bind("<Return>", lambda _: self._start_pairing())
        self._button(page, "Get a code", self._start_pairing, strong=True).pack(anchor="w")
        if self._engine.status.problem:
            self._text(page, self._engine.status.problem, colour=self._c.warning, above=14)

    def _pairing(self, page: tk.Frame) -> None:
        if self._code is None:
            self._text(page, "Getting a code…", size=16, bold=True, above=28)
            self._text(page, "The first time can take a minute.", colour=self._c.muted, above=4)
            return
        code, number = self._code
        self._text(page, "1. Send this to BudByte on Telegram", bold=True, above=28)
        self._big(page, f"/pair {code}")
        self._text(page, "2. Pick this number there", bold=True, above=20)
        self._big(page, number)
        self._text(
            page,
            "You can also type the code on the website, under Devices. It works for 10 minutes. "
            "Never send it to anyone else.",
            colour=self._c.muted,
            above=16,
        )

    def _big(self, page: tk.Frame, text: str) -> None:
        """Large and selectable, so it can be copied."""
        shown = tk.Entry(
            page,
            font=("Consolas", 22),
            relief="flat",
            bg=self._c.surface,
            fg=self._c.text,
            readonlybackground=self._c.surface,
            justify="center",
        )
        shown.insert(0, text)
        shown.configure(state="readonly")
        shown.pack(fill="x", ipady=self._px(10), pady=(self._px(8), 0))

    def _tabs(self, page: tk.Frame) -> None:
        row = self._row(page, above=20)
        for tab, name in TABS:
            chosen = tab == self._tab
            holder = tk.Frame(row, bg=self._c.primary if chosen else self._c.bg)
            holder.pack(side="left", padx=(0, self._px(16)))
            button = self._link(holder, name, lambda tab=tab: self._open(tab), quiet=not chosen)
            button.configure(font=(FONT, 11, "bold"))
            button.pack(pady=(0, self._px(2)))
        tk.Frame(page, bg=self._c.line, height=1).pack(fill="x")

    def _allowed(self, page: tk.Frame) -> None:
        config = self._engine.config
        if self._problem:
            self._text(page, self._problem, colour=self._c.warning, above=12)
        body = self._scrolling(page)
        downloads = Path.home() / "Downloads"
        folders: list[tuple[str, Callable[[], object]]] = [("Add a folder", self._pick_folder)]
        if downloads not in config.folders and downloads.is_dir():
            folders.insert(
                0, ("Add Downloads", lambda: self._change(lambda c: add_folder(c, downloads)))
            )
        self._list(
            body,
            "folders",
            "Folders",
            "BudByte can look for files in these, and open them.",
            [(str(f), f.name or str(f), str(f)) for f in config.folders],
            folders,
        )
        self._list(
            body,
            "apps",
            "Apps",
            "BudByte can start these.",
            [(name, name, str(path)) for name, path in config.apps.items()],
            [("Add an app", self._pick_app)],
        )
        self._list(
            body,
            "sites",
            "Sites",
            "BudByte can open these in your browser.",
            [(name, name, url) for name, url in config.sites.items()],
            [],
        )
        self._text(body, "Site address", bold=True, size=9, above=8)
        row = self._row(body, above=4)
        site = self._entry(row, self._site)
        site.pack(side="left", fill="both", expand=True, padx=(0, self._px(8)))
        site.bind("<Return>", lambda _: self._add_site())
        self._button(row, "Add site", self._add_site).pack(side="left")

    def _list(
        self,
        body: tk.Frame,
        what: Lists,
        title: str,
        about: str,
        rows: Sequence[tuple[str, str, str]],
        buttons: Sequence[tuple[str, Callable[[], object]]],
    ) -> None:
        self._text(body, title, size=11, bold=True, above=20)
        self._text(body, about, colour=self._c.muted)
        for key, name, detail in rows:
            card = tk.Frame(body, bg=self._c.surface, padx=self._px(12), pady=self._px(6))
            card.pack(fill="x", pady=(self._px(6), 0))
            self._link(
                card, "Remove", lambda key=key: self._change(lambda c: remove(c, what, key))
            ).pack(side="right")
            left = tk.Frame(card, bg=self._c.surface)
            left.pack(side="left", fill="x", expand=True)
            self._text(left, _short(name, 34), bold=True)
            self._text(left, _short(detail, 46), colour=self._c.muted, size=9)
        if buttons:
            row = self._row(body, above=8)
            for text, do in buttons:
                self._button(row, text, do).pack(side="left", padx=(0, self._px(8)))

    def _recent(self, page: tk.Frame) -> None:
        body = self._scrolling(page)
        entries = self._engine.journal.recent()
        if not entries:
            self._text(body, "Nothing yet", size=11, bold=True, above=20)
            self._text(body, "Everything BudByte does here is listed.", colour=self._c.muted)
        for entry in entries:
            card = tk.Frame(body, bg=self._c.surface, padx=self._px(12), pady=self._px(8))
            card.pack(fill="x", pady=(self._px(8), 0))
            self._text(card, words.entry(entry.kind, entry.code))
            when = entry.at.astimezone().strftime("%d %b, %H:%M")
            self._text(card, when, colour=self._c.muted, size=9)

    def _pc(self, page: tk.Frame) -> None:
        config = self._engine.config
        self._text(page, f"Connected to {self._engine.status.owner}", size=11, bold=True, above=20)
        self._text(page, "Only that account can use this PC.", colour=self._c.muted)
        self._switch(
            page,
            "Keep this PC awake while it's plugged in",
            "BudByte can't reach a sleeping PC.",
            config.keep_awake,
            lambda on: self._change(lambda c: c.model_copy(update={"keep_awake": on})),
        )
        if getattr(sys, "frozen", False):
            self._switch(
                page, "Start when I sign in to Windows", "", starts_at_login(), start_at_login
            )
        self._button(page, "Disconnect this PC", self._disconnect).pack(
            anchor="w", pady=(self._px(28), 0)
        )

    # --- small parts ---

    def _row(self, parent: tk.Misc, *, above: int = 0) -> tk.Frame:
        row = tk.Frame(parent, bg=self._c.bg)
        row.pack(fill="x", pady=(self._px(above), 0))
        return row

    def _text(
        self,
        parent: tk.Misc,
        text: str,
        *,
        size: int = 10,
        bold: bool = False,
        colour: str | None = None,
        above: int = 0,
    ) -> None:
        label = tk.Label(
            parent,
            text=text,
            font=(FONT, size, "bold" if bold else "normal"),
            fg=colour or self._c.text,
            bg=str(parent.cget("bg")),
            anchor="w",
            justify="left",
            padx=0,
        )
        label.pack(fill="x", pady=(self._px(above), 0))
        label.bind("<Configure>", lambda e: label.configure(wraplength=e.width))

    def _button(
        self, parent: tk.Misc, text: str, do: Callable[[], object], *, strong: bool = False
    ) -> tk.Button:
        c = self._c
        return tk.Button(
            parent,
            text=text,
            command=do,
            font=(FONT, 10, "bold"),
            relief="flat",
            overrelief="flat",
            bd=0,
            cursor="hand2",
            padx=self._px(14),
            pady=self._px(6),
            bg=c.primary if strong else c.line,
            fg=c.on_primary if strong else c.text,
            activebackground=c.text,
            activeforeground=c.bg,
        )

    def _link(
        self, parent: tk.Misc, text: str, do: Callable[[], object], *, quiet: bool = False
    ) -> tk.Button:
        button = self._button(parent, text, do)
        ground = self._c.bg if parent.master and parent.cget("bg") != self._c.surface else None
        button.configure(
            bg=ground or self._c.surface,
            fg=self._c.muted if quiet else self._c.primary,
            padx=self._px(4),
        )
        return button

    def _entry(self, parent: tk.Misc, value: tk.StringVar) -> tk.Entry:
        c = self._c
        return tk.Entry(
            parent,
            textvariable=value,
            font=(FONT, 11),
            relief="flat",
            bg=c.surface,
            fg=c.text,
            insertbackground=c.text,
            highlightthickness=self._px(1),
            highlightbackground=c.muted,
            highlightcolor=c.primary,
        )

    def _switch(
        self, page: tk.Frame, text: str, about: str, on: bool, do: Callable[[bool], object]
    ) -> None:
        value = tk.BooleanVar(self._root, on)
        c = self._c
        box = tk.Checkbutton(
            page,
            text=text,
            variable=value,
            command=lambda: do(value.get()),
            font=(FONT, 10, "bold"),
            fg=c.text,
            bg=c.bg,
            selectcolor=c.surface,
            activebackground=c.bg,
            activeforeground=c.text,
            anchor="w",
            padx=0,
            cursor="hand2",
        )
        box.pack(fill="x", pady=(self._px(20), 0))
        if about:
            self._text(page, about, colour=c.muted)

    def _scrolling(self, page: tk.Frame) -> tk.Frame:
        canvas: Any = tk.Canvas(page, bg=self._c.bg, highlightthickness=0)
        bar = ttk.Scrollbar(page, command=canvas.yview, style="Vertical.TScrollbar")
        body = tk.Frame(canvas, bg=self._c.bg)
        inside = canvas.create_window(0, 0, window=body, anchor="nw")

        def fit(_: object) -> None:
            canvas.itemconfigure(inside, width=canvas.winfo_width())
            canvas.configure(scrollregion=(0, 0, 0, body.winfo_reqheight()))
            if body.winfo_reqheight() > canvas.winfo_height():
                bar.pack(side="right", fill="y", before=canvas, padx=(self._px(8), 0))
            else:
                bar.pack_forget()
                canvas.yview_moveto(0)

        def wheel(event: tk.Event[tk.Misc]) -> None:
            if body.winfo_reqheight() > canvas.winfo_height():
                canvas.yview_scroll(-event.delta // 120, "units")

        canvas.configure(yscrollcommand=bar.set, yscrollincrement=self._px(24))
        canvas.pack(side="left", fill="both", expand=True)
        body.bind("<Configure>", fit)
        canvas.bind("<Configure>", fit)
        self._root.bind("<MouseWheel>", wheel)
        return body

    # --- what the buttons do ---

    def _open(self, tab: Tab) -> None:
        self._tab, self._problem = tab, None
        self.refresh()

    def _start_pairing(self) -> None:
        name = self._pc_name.get().strip()[:60] or "My PC"

        def got(code: str, number: str) -> None:
            self._code = (code, number)
            self.refresh()

        # The engine calls from its own thread.
        self._engine.pair(name, lambda code, number: self._soon(lambda: got(code, number)))

    def _change(self, how: Callable[[Config], Config]) -> bool:
        self._problem = None
        try:
            self._engine.save(how(self._engine.config))
        except SettingError as exc:
            self._problem = str(exc)
        except OSError:
            self._problem = "I couldn't save that. Is the disk full?"
        self.refresh()
        return self._problem is None

    def _pick_folder(self) -> None:
        chosen = filedialog.askdirectory(parent=self._root, title="Choose a folder", mustexist=True)
        if chosen:
            self._change(lambda c: add_folder(c, Path(chosen)))

    def _pick_app(self) -> None:
        chosen = filedialog.askopenfilename(
            parent=self._root,
            title="Choose a program",
            initialdir=os.environ.get("PROGRAMFILES"),
            filetypes=[("Programs", "*.exe")],
        )
        if chosen:
            self._change(lambda c: add_app(c, Path(chosen)))

    def _add_site(self) -> None:
        typed = self._site.get()
        if self._change(lambda c: add_site(c, typed)):
            self._site.set("")

    def _disconnect(self) -> None:
        if messagebox.askokcancel(
            "Disconnect this PC?",
            "BudByte can't use this PC until you pair it again. "
            "It stays in your list of devices until you remove it there.",
            parent=self._root,
        ):
            self._engine.unpair()


def _short(text: str, limit: int) -> str:
    """The end of a path says more than its start."""
    return text if len(text) <= limit else "…" + text[-(limit - 1) :]
