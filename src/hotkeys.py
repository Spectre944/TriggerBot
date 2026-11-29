"""
Глобальные клавиши (работают, когда фокус в игре) через GetAsyncKeyState.

Опрос, а не хук: проще, не требует отдельного цикла сообщений и не мешает игре.
"""
from __future__ import annotations

import ctypes
import sys
from typing import Callable, Optional

IS_WINDOWS = sys.platform == "win32"

_NAMED = {
    "LBUTTON": 0x01, "RBUTTON": 0x02, "MBUTTON": 0x04,
    "XBUTTON1": 0x05, "MOUSE4": 0x05, "XBUTTON2": 0x06, "MOUSE5": 0x06,
    "BACKSPACE": 0x08, "TAB": 0x09, "ENTER": 0x0D, "SHIFT": 0x10, "CTRL": 0x11, "CONTROL": 0x11,
    "ALT": 0x12, "PAUSE": 0x13, "CAPSLOCK": 0x14, "ESC": 0x1B, "SPACE": 0x20,
    "PAGEUP": 0x21, "PAGEDOWN": 0x22, "END": 0x23, "HOME": 0x24,
    "LEFT": 0x25, "UP": 0x26, "RIGHT": 0x27, "DOWN": 0x28, "INSERT": 0x2D, "DELETE": 0x2E,
    "LSHIFT": 0xA0, "RSHIFT": 0xA1, "LCTRL": 0xA2, "RCTRL": 0xA3, "LALT": 0xA4, "RALT": 0xA5,
    "SCROLLLOCK": 0x91, "NUMLOCK": 0x90, "`": 0xC0, "~": 0xC0,
}
_NAMED.update({f"F{i}": 0x70 + i - 1 for i in range(1, 25)})
_NAMED.update({f"NUM{i}": 0x60 + i for i in range(10)})


def parse_key(name: str) -> int:
    """'F8', 'mouse5', 'alt', 'q', '0x75' -> virtual-key code."""
    n = name.strip().upper().replace(" ", "")
    if not n:
        raise ValueError("Пустое имя клавиши")
    if n.startswith("0X"):
        return int(n, 16)
    if n in _NAMED:
        return _NAMED[n]
    if len(n) == 1 and (n.isalpha() or n.isdigit()):
        return ord(n)  # VK для A–Z и 0–9 совпадает с ASCII
    raise ValueError(f"Неизвестная клавиша {name!r} (примеры: F8, mouse5, alt, q)")


class KeyReader:
    """is_down(vk). На не-Windows всегда False; в тестах можно подменить set_fake()."""

    def __init__(self):
        self._fake: Optional[Callable[[int], bool]] = None
        self._get = None
        if IS_WINDOWS:
            self._get = ctypes.WinDLL("user32").GetAsyncKeyState
            self._get.argtypes = (ctypes.c_int,)
            self._get.restype = ctypes.c_short

    def set_fake(self, fn: Optional[Callable[[int], bool]]) -> None:
        self._fake = fn

    def is_down(self, vk: int) -> bool:
        if self._fake is not None:
            return bool(self._fake(vk))
        if self._get is None:
            return False
        return bool(self._get(vk) & 0x8000)


class EdgeDetector:
    """Отлавливает момент нажатия (переход отпущена -> нажата)."""

    def __init__(self):
        self._was = False

    def pressed(self, down: bool) -> bool:
        rising = down and not self._was
        self._was = down
        return rising
