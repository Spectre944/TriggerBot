"""
Ввод мыши.

    mouse = Mouse()                    # SendInput на Windows, «сухой» режим на других ОС
    mouse.click()                      # блокирующий клик ЛКМ (нажать, подержать hold_ms, отпустить)
    mouse.click_async()                # клик в фоновом потоке — не тормозит цикл детектора
    with mouse.hold("left"): ...       # держать кнопку, пока внутри блока
    mouse.close()                      # отпускает всё, что нажато, и гасит поток

Время удержания важно: многие игры читают состояние кнопки раз в кадр, и слишком
короткое нажатие (down+up в одном кадре) они просто не замечают. 20–40 мс обычно хватает.
"""
from __future__ import annotations

import ctypes
import queue
import sys
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Callable, Optional, Protocol

BUTTONS = ("left", "right", "middle")
IS_WINDOWS = sys.platform == "win32"


# =============================================================================== backends
class MouseBackend(Protocol):
    name: str

    def down(self, button: str) -> None: ...
    def up(self, button: str) -> None: ...


# --- структуры SendInput. Типы фиксированной ширины, чтобы раскладка совпадала с Windows x64.
_LONG, _DWORD, _WORD = ctypes.c_int32, ctypes.c_uint32, ctypes.c_uint16
_ULONG_PTR = ctypes.c_size_t


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", _LONG), ("dy", _LONG), ("mouseData", _DWORD),
                ("dwFlags", _DWORD), ("time", _DWORD), ("dwExtraInfo", _ULONG_PTR)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", _WORD), ("wScan", _WORD), ("dwFlags", _DWORD),
                ("time", _DWORD), ("dwExtraInfo", _ULONG_PTR)]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", _DWORD), ("wParamL", _WORD), ("wParamH", _WORD)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", _DWORD), ("u", _INPUTUNION)]


INPUT_MOUSE = 0
_FLAGS = {  # button: (down, up)
    "left": (0x0002, 0x0004),
    "right": (0x0008, 0x0010),
    "middle": (0x0020, 0x0040),
}


class SendInputBackend:
    """Windows SendInput — тот же путь, что у настоящей мыши через драйвер ввода."""

    name = "SendInput"

    def __init__(self):
        if not IS_WINDOWS:
            raise RuntimeError("SendInput есть только в Windows")
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        self._send = user32.SendInput
        self._send.argtypes = (ctypes.c_uint, ctypes.POINTER(INPUT), ctypes.c_int)
        self._send.restype = ctypes.c_uint
        # Таймер Windows по умолчанию тикает раз в ~15.6 мс — sleep(0.02) мог бы стать 31 мс.
        self._winmm = ctypes.WinDLL("winmm")
        self._winmm.timeBeginPeriod(1)

    def _emit(self, flags: int) -> None:
        inp = INPUT(type=INPUT_MOUSE)
        inp.mi = MOUSEINPUT(0, 0, 0, flags, 0, 0)
        if self._send(1, ctypes.byref(inp), ctypes.sizeof(INPUT)) != 1:
            err = ctypes.get_last_error()
            raise OSError(err, "SendInput заблокирован (если игра запущена от администратора — "
                               "запусти и эту программу от администратора)")

    def down(self, button: str) -> None:
        self._emit(_FLAGS[button][0])

    def up(self, button: str) -> None:
        self._emit(_FLAGS[button][1])

    def close(self) -> None:
        try:
            self._winmm.timeEndPeriod(1)
        except Exception:  # noqa: BLE001
            pass


class DryRunBackend:
    """Ничего не нажимает, только запоминает события. Для тестов и не-Windows."""

    name = "dry-run"

    def __init__(self):
        self.events: list[tuple[float, str, str]] = []

    def down(self, button: str) -> None:
        self.events.append((time.perf_counter(), "down", button))

    def up(self, button: str) -> None:
        self.events.append((time.perf_counter(), "up", button))


def default_backend() -> MouseBackend:
    return SendInputBackend() if IS_WINDOWS else DryRunBackend()


# =============================================================================== timing
def precise_sleep(seconds: float) -> None:
    """sleep с добивкой в цикле: стабильные 20–40 мс вместо «как повезёт с таймером»."""
    if seconds <= 0:
        return
    end = time.perf_counter() + seconds
    if seconds > 0.003:
        time.sleep(seconds - 0.002)
    while time.perf_counter() < end:
        pass


# =============================================================================== Mouse
@dataclass
class MouseStats:
    clicks: int = 0           # реально отправленные клики
    simulated: int = 0        # клики в режиме dry_run
    skipped_busy: int = 0     # click_async, пока предыдущий ещё не закончился
    skipped_rate: int = 0     # отброшено ограничением min_interval_ms
    errors: int = 0
    last_error: str = ""
    last_click_t: Optional[float] = None
    history: list[float] = field(default_factory=list)  # perf_counter() последних кликов


class Mouse:
    def __init__(self, backend: Optional[MouseBackend] = None, button: str = "left",
                 hold_ms: float = 30.0, min_interval_ms: float = 0.0, dry_run: bool = False,
                 on_click: Optional[Callable[[str, bool], None]] = None):
        """
        button          — кнопка по умолчанию: left / right / middle
        hold_ms         — сколько держать кнопку нажатой
        min_interval_ms — не чаще одного клика за это время (страховка от «пулемёта»)
        dry_run         — не нажимать по-настоящему, только считать
        on_click        — колбэк (button, real) после каждого клика
        """
        self.backend = backend or default_backend()
        self.button = button
        self.hold_ms = hold_ms
        self.min_interval_ms = min_interval_ms
        self.dry_run = dry_run
        self.on_click = on_click
        self.stats = MouseStats()

        self._lock = threading.Lock()          # одно нажатие за раз
        self._pressed: set[str] = set()
        self._queue: queue.Queue = queue.Queue(maxsize=1)
        self._worker: Optional[threading.Thread] = None
        self._closed = False

    # ------------------------------------------------------------------ basic
    @property
    def backend_name(self) -> str:
        return "dry-run" if self.dry_run else self.backend.name

    def press(self, button: Optional[str] = None) -> None:
        button = self._check(button)
        if not self.dry_run:
            self.backend.down(button)
        self._pressed.add(button)

    def release(self, button: Optional[str] = None) -> None:
        button = self._check(button)
        if button in self._pressed:
            self._pressed.discard(button)
            if not self.dry_run:
                self.backend.up(button)

    def release_all(self) -> None:
        for b in list(self._pressed):
            try:
                self.release(b)
            except Exception:  # noqa: BLE001
                pass

    @contextmanager
    def hold(self, button: Optional[str] = None):
        self.press(button)
        try:
            yield
        finally:
            self.release(button)

    # ------------------------------------------------------------------ click
    def click(self, button: Optional[str] = None, hold_ms: Optional[float] = None) -> bool:
        """Блокирующий клик. False — если клик отброшен ограничением частоты или ошибкой."""
        button = self._check(button)
        hold = self.hold_ms if hold_ms is None else hold_ms
        with self._lock:
            now = time.perf_counter()
            last = self.stats.last_click_t
            if last is not None and (now - last) * 1000 < self.min_interval_ms:
                self.stats.skipped_rate += 1
                return False
            try:
                self.press(button)
                precise_sleep(hold / 1000.0)
            except OSError as e:
                self.stats.errors += 1
                self.stats.last_error = str(e)
                return False
            finally:
                try:
                    self.release(button)   # отпускаем ВСЕГДА, даже после исключения
                except OSError as e:
                    self.stats.errors += 1
                    self.stats.last_error = str(e)

            self.stats.last_click_t = now
            self.stats.history.append(now)
            del self.stats.history[:-100]
            if self.dry_run:
                self.stats.simulated += 1
            else:
                self.stats.clicks += 1
        if self.on_click:
            self.on_click(button, not self.dry_run)
        return True

    def click_async(self, button: Optional[str] = None, hold_ms: Optional[float] = None) -> bool:
        """Клик в фоновом потоке. Если предыдущий ещё не закончился — пропускаем (False)."""
        if self._closed:
            return False
        button = self._check(button)
        self._ensure_worker()
        try:
            self._queue.put_nowait((button, hold_ms))
            return True
        except queue.Full:
            self.stats.skipped_busy += 1
            return False

    def wait_idle(self, timeout: float = 1.0) -> None:
        """Дождаться, пока фоновые клики отработают (для тестов)."""
        end = time.perf_counter() + timeout
        while (self._queue.unfinished_tasks or self._lock.locked()) and time.perf_counter() < end:
            time.sleep(0.001)

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        if self._worker is not None:
            self._queue.put(None)
            self._worker.join(timeout=1)
        self.release_all()
        close = getattr(self.backend, "close", None)
        if close:
            close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    # ------------------------------------------------------------------ internals
    def _check(self, button: Optional[str]) -> str:
        button = button or self.button
        if button not in BUTTONS:
            raise ValueError(f"Неизвестная кнопка {button!r}, допустимо: {', '.join(BUTTONS)}")
        return button

    def _ensure_worker(self) -> None:
        if self._worker is None or not self._worker.is_alive():
            self._worker = threading.Thread(target=self._run, name="mouse-clicker", daemon=True)
            self._worker.start()

    def _run(self) -> None:
        while True:
            item = self._queue.get()
            try:
                if item is None:
                    return
                self.click(*item)
            finally:
                self._queue.task_done()


# старое имя класса из первой версии проекта
User_IO = Mouse
