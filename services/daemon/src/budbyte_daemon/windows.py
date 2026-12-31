"""Every call into Windows. Each is one small thing; what may be called is decided elsewhere."""

from __future__ import annotations

import sys

if sys.platform != "win32":
    raise ImportError("this part of BudByte runs on Windows only")

import contextlib
import ctypes
import logging
import os
import subprocess
import threading
import time
import winreg
from collections.abc import Callable
from ctypes import wintypes
from pathlib import Path
from typing import Any
from uuid import UUID

import comtypes
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from keyring.backends.Windows import WinVaultKeyring
from keyring.errors import PasswordDeleteError
from pycaw.pycaw import AudioUtilities

from budbyte_protocol.signing import private_key_from_text, private_key_to_text

log = logging.getLogger(__name__)

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_user32.OpenInputDesktop.restype = wintypes.HANDLE
_user32.CloseDesktop.argtypes = [wintypes.HANDLE]
_user32.GetParent.argtypes = [wintypes.HWND]
_user32.GetParent.restype = wintypes.HWND
_kernel32.CreateEventW.restype = wintypes.HANDLE
_kernel32.SetEvent.argtypes = [wintypes.HANDLE]
_kernel32.OpenEventW.restype = wintypes.HANDLE
_kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
_kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]

_SWITCH_DESKTOP = 0x0100
_KEY_UP = 0x0002
_MEDIA_KEYS = {"next": 0xB0, "previous": 0xB1, "play_pause": 0xB3}
_STAY_AWAKE = 0x80000001  # ES_CONTINUOUS | ES_SYSTEM_REQUIRED
_AS_USUAL = 0x80000000
_ALREADY_EXISTS = 183
_FOREVER = 0xFFFFFFFF
_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
_THEME_KEY = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
_NAME = "BudByte"
_BELL = "Local\\BudBytePC"
_STOP = "Local\\BudBytePC.stop"
_MAY_WAIT = 0x00100000


class _Power(ctypes.Structure):
    _fields_ = (
        ("plugged_in", ctypes.c_ubyte),
        ("battery", ctypes.c_ubyte),
        ("percent", ctypes.c_ubyte),
        ("saver", ctypes.c_ubyte),
        ("seconds", wintypes.DWORD),
        ("full_seconds", wintypes.DWORD),
    )


class WindowsMachine:
    def is_locked(self) -> bool:
        """The lock screen is a desktop of its own that no ordinary program may open."""
        desktop = _user32.OpenInputDesktop(0, False, _SWITCH_DESKTOP)
        if not desktop:
            return True
        _user32.CloseDesktop(desktop)
        return False

    def lock(self) -> None:
        if not _user32.LockWorkStation():
            raise ctypes.WinError(ctypes.get_last_error())

    def mute(self, on: bool) -> None:
        self._volume(lambda volume: volume.SetMute(on, None))

    def set_volume(self, percent: int) -> None:
        self._volume(lambda volume: volume.SetMasterVolumeLevelScalar(percent / 100, None))

    @staticmethod
    def _volume(change: Callable[[Any], object]) -> None:
        # Actions run in worker threads, and each thread must open COM for itself.
        comtypes.CoInitialize()
        try:
            speakers: Any = AudioUtilities.GetSpeakers()
            change(speakers.EndpointVolume)
            del speakers
        finally:
            comtypes.CoUninitialize()

    def media(self, op: str) -> None:
        key = _MEDIA_KEYS[op]
        _user32.keybd_event(key, 0, 0, 0)
        _user32.keybd_event(key, 0, _KEY_UP, 0)

    def start_app(self, path: Path) -> None:
        subprocess.Popen(  # noqa: S603 - a program the owner chose, no arguments, no shell
            [str(path)],
            cwd=path.parent,
            close_fds=True,
            creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP,
        )

    def open_folder(self, path: Path) -> None:
        os.startfile(path, "explore")  # noqa: S606 - an allowed folder, checked by the policy

    def open_site(self, url: str) -> None:
        if not url.startswith("https://"):  # checked before; startfile can also run programs
            raise ValueError("not a site")
        os.startfile(url)  # noqa: S606

    def keep_awake(self, on: bool) -> None:
        power = _Power()
        plugged_in = _kernel32.GetSystemPowerStatus(ctypes.byref(power)) and power.plugged_in == 1
        _kernel32.SetThreadExecutionState(_STAY_AWAKE if on and plugged_in else _AS_USUAL)


def first_one(show: Callable[[], None], stop: Callable[[], None]) -> bool:
    """False when BudByte already runs for this user; that one is asked to show its window.
    Otherwise ``show`` is called, in a thread of its own, each time BudByte is started again, and
    ``stop`` when the installer needs it closed."""
    bell = _kernel32.CreateEventW(None, False, False, _BELL)
    if ctypes.get_last_error() == _ALREADY_EXISTS:
        _kernel32.SetEvent(bell)
        return False

    def listen(event: int, call: Callable[[], None]) -> None:
        while _kernel32.WaitForSingleObject(event, _FOREVER) == 0:
            call()

    ending = _kernel32.CreateEventW(None, False, False, _STOP)
    for event, call in ((bell, show), (ending, stop)):
        threading.Thread(target=listen, args=(event, call), name="bell", daemon=True).start()
    return True


def stop_running(seconds: float = 20) -> bool:
    """Close the BudByte that runs for this user. True once none does."""
    ending = _kernel32.CreateEventW(None, False, False, _STOP)
    _kernel32.SetEvent(ending)
    _kernel32.CloseHandle(ending)
    until = time.monotonic() + seconds
    while running := _kernel32.OpenEventW(_MAY_WAIT, False, _BELL):
        _kernel32.CloseHandle(running)
        if time.monotonic() > until:
            return False
        time.sleep(0.2)
    return True


def dark_mode() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _THEME_KEY) as key:
            return winreg.QueryValueEx(key, "AppsUseLightTheme")[0] == 0
    except OSError:
        return False


def sharp_text() -> None:
    """Without this Windows draws the window small and stretches it."""
    with contextlib.suppress(OSError):
        ctypes.WinDLL("shcore").SetProcessDpiAwareness(1)


def dark_title_bar(window: int, on: bool) -> None:
    value = ctypes.c_int(on)
    dwm = ctypes.WinDLL("dwmapi")
    dwm.DwmSetWindowAttribute(
        wintypes.HWND(_user32.GetParent(window)), 20, ctypes.byref(value), ctypes.sizeof(value)
    )


def starts_at_login() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY) as key:
            winreg.QueryValueEx(key, _NAME)
    except FileNotFoundError:
        return False
    return True


def start_at_login(on: bool) -> None:
    """Only for the installed program: from the project folder there is nothing to start."""
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        if on:
            command = f'"{sys.executable}" --quiet'
            winreg.SetValueEx(key, _NAME, 0, winreg.REG_SZ, command)
        elif starts_at_login():
            winreg.DeleteValue(key, _NAME)


class WindowsKeys:
    """Windows Credential Manager: encrypted by Windows, for this Windows account only."""

    _SERVICE = "BudByte PC"

    def load(self, device_id: UUID) -> Ed25519PrivateKey | None:
        text = self._vault().get_password(self._SERVICE, str(device_id))
        return private_key_from_text(text) if text else None

    def save(self, device_id: UUID, key: Ed25519PrivateKey) -> None:
        self._vault().set_password(self._SERVICE, str(device_id), private_key_to_text(key))

    def delete(self, device_id: UUID) -> None:
        try:
            self._vault().delete_password(self._SERVICE, str(device_id))
        except PasswordDeleteError:
            log.info("no key to delete")

    @staticmethod
    def _vault() -> Any:
        # Named, not looked up: on a PC without it, a key must never end in a plain file.
        return WinVaultKeyring()
