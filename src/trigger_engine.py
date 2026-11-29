"""
Рабочий цикл: захват -> детектор -> клик. Живёт в своём потоке, GUI его не тормозит.

    engine = TriggerEngine(ScreenSource(...), MotionDetector(cfg), Mouse())
    engine.start()
    engine.armed = True          # или горячая клавиша (F8 по умолчанию)
    snap = engine.snapshot()     # последний кадр, результат детектора и статистика — для GUI
    engine.stop()

Пока engine не «взведён» (armed=False), детектор всё равно работает и считает
срабатывания, но клики не отправляются — удобно настраивать параметры вживую.
"""
from __future__ import annotations

import threading
import time
import traceback
from collections import deque
from dataclasses import dataclass, field
from typing import Callable, Optional

import numpy as np

from .hotkeys import EdgeDetector, KeyReader, parse_key
from .processing import MotionDetector, MotionResult
from .user_io import Mouse

ARM_TOGGLE = "toggle"   # клавиша включает/выключает
ARM_HOLD = "hold"       # работает, только пока клавиша зажата


@dataclass
class EngineEvent:
    t: float            # секунды с момента старта
    kind: str           # "click" | "dry" | "idle" (сработал, но не взведён) | "info" | "error"
    text: str = ""
    n: int = 0          # порядковый номер — чтобы GUI брал только новые события


@dataclass
class EngineSnapshot:
    running: bool
    armed: bool
    frame: Optional[np.ndarray]
    result: Optional[MotionResult]
    frames: int
    fps: float
    proc_ms: float
    fires: int
    clicks: int
    error: str
    events: list[EngineEvent] = field(default_factory=list)


class TriggerEngine:
    def __init__(self, source, detector: MotionDetector, mouse: Mouse,
                 keys: Optional[KeyReader] = None, toggle_key: str = "F8",
                 arm_mode: str = ARM_TOGGLE,
                 on_event: Optional[Callable[[EngineEvent], None]] = None):
        self.source = source
        self.detector = detector
        self.mouse = mouse
        self.keys = keys or KeyReader()
        self.on_event = on_event
        self.arm_mode = arm_mode
        self._toggle_vk = parse_key(toggle_key)
        self._edge = EdgeDetector()

        self._armed = False
        self._running = False
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()
        self._reset_requested = False

        self._t0 = time.perf_counter()
        self._frame: Optional[np.ndarray] = None
        self._result: Optional[MotionResult] = None
        self._frames = 0
        self._fires = 0
        self._clicks = 0
        self._proc_ms = 0.0
        self._times: deque[float] = deque(maxlen=120)
        self._events: deque[EngineEvent] = deque(maxlen=200)
        self._event_n = 0
        self._error = ""

    # ------------------------------------------------------------------ control
    @property
    def armed(self) -> bool:
        return self._armed

    @armed.setter
    def armed(self, value: bool) -> None:
        value = bool(value)
        if value != self._armed:
            self._armed = value
            # свежий старт: не выстрелить «хвостом» состояния, накопленного в выключенном режиме
            self._reset_requested = True
            self._log("info", "ВКЛЮЧЁН" if value else "выключен")

    @property
    def running(self) -> bool:
        return self._running

    def set_toggle_key(self, name: str) -> None:
        self._toggle_vk = parse_key(name)   # ValueError наружу — GUI покажет

    def request_reset(self) -> None:
        self._reset_requested = True

    def start(self) -> "TriggerEngine":
        if self._running:
            return self
        self._stop.clear()
        self._error = ""
        self._t0 = time.perf_counter()
        self._running = True
        self._thread = threading.Thread(target=self._run, name="trigger-engine", daemon=True)
        self._thread.start()
        return self

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2)
            self._thread = None
        self._running = False
        self.armed = False
        self.mouse.release_all()

    def snapshot(self) -> EngineSnapshot:
        with self._lock:
            return EngineSnapshot(
                running=self._running, armed=self._armed,
                frame=self._frame, result=self._result,
                frames=self._frames,
                fps=self._fps(), proc_ms=self._proc_ms,
                fires=self._fires, clicks=self._clicks, error=self._error,
                events=list(self._events),
            )

    # ------------------------------------------------------------------ loop
    def _run(self) -> None:
        try:
            self.source.start()
            self._log("info", "захват запущен")
            while not self._stop.is_set():
                self._poll_keys()
                frame = self.source.read(timeout=0.1)
                if frame is None:
                    continue
                self._process(frame[..., :3])
        except Exception as e:  # noqa: BLE001
            self._error = f"{type(e).__name__}: {e}"
            self._log("error", self._error)
            traceback.print_exc()
        finally:
            try:
                self.source.stop()
            except Exception:  # noqa: BLE001
                pass
            self.mouse.release_all()
            self._running = False
            self._armed = False

    def _poll_keys(self) -> None:
        down = self.keys.is_down(self._toggle_vk)
        if self.arm_mode == ARM_HOLD:
            self.armed = down
        elif self._edge.pressed(down):
            self.armed = not self._armed

    def _process(self, frame: np.ndarray) -> None:
        if self._reset_requested:
            self._reset_requested = False
            self.detector.reset(keep_stats=True)

        t = time.perf_counter()
        now_ms = (t - self._t0) * 1000.0
        res = self.detector.process(frame, now_ms)

        if res.fired:
            self._fires += 1
            zone = f"зона {res.zone_ratio * 100:.0f}%"
            if self._armed:
                if self.mouse.click_async():
                    self._clicks += 1
                    self._log("dry" if self.mouse.dry_run else "click", zone)
                else:
                    self._log("info", "клик пропущен: предыдущий ещё не закончился")
            else:
                self._log("idle", zone)

        dt = (time.perf_counter() - t) * 1000.0
        with self._lock:
            self._frame = frame
            self._result = res
            self._frames += 1
            self._proc_ms = dt if self._frames == 1 else self._proc_ms * 0.9 + dt * 0.1
            self._times.append(t)

    def _fps(self) -> float:
        if len(self._times) < 2:
            return 0.0
        span = self._times[-1] - self._times[0]
        return (len(self._times) - 1) / span if span > 0 else 0.0

    def _log(self, kind: str, text: str = "") -> None:
        self._event_n += 1
        ev = EngineEvent(time.perf_counter() - self._t0, kind, text, self._event_n)
        with self._lock:
            self._events.append(ev)
        if self.on_event:
            self.on_event(ev)
