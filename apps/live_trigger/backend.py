from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import Property as _P
from PySide6.QtCore import QObject, QTimer, Signal, Slot
from PySide6.QtGui import QGuiApplication

from src.hotkeys import parse_key
from src.processing import MotionConfig, MotionDetector, MotionState
from src.processing.visualize import mask_image
from src.qt_detector import DetectorSettings
from src.qt_props import ro_property, rw_property
from src.qt_utils import FrameProvider
from src.region import Region, parse_region
from src.sources import DemoSource, ScreenSource
from src.trigger_engine import ARM_TOGGLE, TriggerEngine
from src.user_io import Mouse

CONFIG_PATH = Path.home() / ".triggerbot" / "live_trigger.json"

STATE_RU = {
    MotionState.IDLE: "ожидание",
    MotionState.ARMING: "подтверждение",
    MotionState.PENDING: "задержка",
    MotionState.COOLDOWN: "кулдаун",
    MotionState.WAIT_CALM: "ждём покоя",
}
EVENT_RU = {"click": "КЛИК", "dry": "клик (тест)", "idle": "сработал (выкл.)",
            "info": "·", "error": "ОШИБКА"}


class LiveTriggerBackend(QObject):
    settingsChanged = Signal()
    regionChanged = Signal()
    statusChanged = Signal()
    frameChanged = Signal()
    clicked = Signal()

    def __init__(self, provider: FrameProvider, parent=None):
        super().__init__(parent)
        self.provider = provider
        self.detector = MotionDetector(MotionConfig())
        self.mouse = Mouse(hold_ms=30, min_interval_ms=0)
        self.engine: TriggerEngine | None = None
        self._settings = DetectorSettings(self.detector, on_reset=self._reset_detector, parent=self)

        scr = QGuiApplication.primaryScreen()
        self._dpr = scr.devicePixelRatio() if scr else 1.0
        g = scr.geometry() if scr else None
        # wincam (DXGI) работает в физических пикселях, Qt — в логических
        self._screen_w = int(round(g.width() * self._dpr)) if g else 1920
        self._screen_h = int(round(g.height() * self._dpr)) if g else 1080
        self._screen_x0 = g.x() if g else 0
        self._screen_y0 = g.y() if g else 0

        # ---- настройки
        self._region_text = "center 200x200"
        self._capture_fps = 120
        self._source_kind = "screen" if ScreenSource.available() else "demo"
        self._arm_mode = ARM_TOGGLE
        self._hotkey = "F8"
        self._button = "left"
        self._hold_ms = 30.0
        self._min_interval = 0.0
        self._dry_run = False
        self._show_overlay = True

        # ---- состояние
        self._region: Region | None = None
        self._region_info = ""
        self._region_ok = False
        self._hotkey_error = ""
        self._running = False
        self._armed = False
        self._status = ""
        self._error = ""
        self._test_countdown = 0
        self._frame_id = 0
        self._fps = 0.0
        self._proc_ms = 0.0
        self._fires = 0
        self._clicks = 0
        self._state = STATE_RU[MotionState.IDLE]
        self._zone_pct = 0.0
        self._ring_pct = 0.0
        self._motion = False
        self._shift = "0, 0"
        self._log: list[str] = []
        self._log_seen = 0

        self._load_config()
        self._apply_mouse()
        self._parse_region()

        self._ui_timer = QTimer(self)
        self._ui_timer.timeout.connect(self._refresh)
        self._ui_timer.start(33)  # GUI ~30 Гц; движок работает в своём потоке на полной скорости

        self._test_timer = QTimer(self)
        self._test_timer.timeout.connect(self._test_tick)

    # ================================================================ properties
    settings = _P(QObject, lambda s: s._settings, constant=True)

    regionText = rw_property(str, "_region_text", regionChanged, "regionChanged", "_parse_region")
    captureFps = rw_property(int, "_capture_fps", settingsChanged, "settingsChanged")
    sourceKind = rw_property(str, "_source_kind", settingsChanged, "settingsChanged")
    armMode = rw_property(str, "_arm_mode", settingsChanged, "settingsChanged", "_apply_engine")
    hotkey = rw_property(str, "_hotkey", settingsChanged, "settingsChanged", "_apply_engine")
    button = rw_property(str, "_button", settingsChanged, "settingsChanged", "_apply_mouse")
    holdMs = rw_property(float, "_hold_ms", settingsChanged, "settingsChanged", "_apply_mouse")
    minIntervalMs = rw_property(float, "_min_interval", settingsChanged, "settingsChanged", "_apply_mouse")
    dryRun = rw_property(bool, "_dry_run", settingsChanged, "settingsChanged", "_apply_mouse")
    showOverlay = rw_property(bool, "_show_overlay", settingsChanged, "settingsChanged")

    regionInfo = ro_property(str, "_region_info", regionChanged)
    regionOk = ro_property(bool, "_region_ok", regionChanged)
    hotkeyError = ro_property(str, "_hotkey_error", settingsChanged)
    screenW = ro_property(int, "_screen_w", regionChanged)
    screenH = ro_property(int, "_screen_h", regionChanged)
    # рамка-подсказка на экране, в логических координатах Qt
    overlayX = _P(float, lambda s: s._screen_x0 + (s._region.x if s._region else 0) / s._dpr, notify=regionChanged)
    overlayY = _P(float, lambda s: s._screen_y0 + (s._region.y if s._region else 0) / s._dpr, notify=regionChanged)
    overlayW = _P(float, lambda s: (s._region.w if s._region else 0) / s._dpr, notify=regionChanged)
    overlayH = _P(float, lambda s: (s._region.h if s._region else 0) / s._dpr, notify=regionChanged)
    regionW = _P(int, lambda s: s._region.w if s._region else 0, notify=regionChanged)
    regionH = _P(int, lambda s: s._region.h if s._region else 0, notify=regionChanged)

    running = ro_property(bool, "_running", statusChanged)
    armed = ro_property(bool, "_armed", statusChanged)
    status = ro_property(str, "_status", statusChanged)
    error = ro_property(str, "_error", statusChanged)
    testCountdown = ro_property(int, "_test_countdown", statusChanged)
    backendName = _P(str, lambda s: s.mouse.backend_name, notify=settingsChanged)
    screenCapture = _P(bool, lambda s: ScreenSource.available(), constant=True)

    frameId = ro_property(int, "_frame_id", frameChanged)
    fps = ro_property(float, "_fps", frameChanged)
    procMs = ro_property(float, "_proc_ms", frameChanged)
    fires = ro_property(int, "_fires", frameChanged)
    clicks = ro_property(int, "_clicks", frameChanged)
    stateName = ro_property(str, "_state", frameChanged)
    zonePct = ro_property(float, "_zone_pct", frameChanged)
    ringPct = ro_property(float, "_ring_pct", frameChanged)
    motion = ro_property(bool, "_motion", frameChanged)
    cameraShift = ro_property(str, "_shift", frameChanged)
    log = _P(list, lambda s: list(s._log), notify=frameChanged)
    mouseErrors = _P(int, lambda s: s.mouse.stats.errors, notify=frameChanged)
    mouseLastError = _P(str, lambda s: s.mouse.stats.last_error, notify=frameChanged)

    # ================================================================ slots
    @Slot()
    def start(self) -> None:
        self.stop()
        if not self._region_ok or self._region is None:
            self._set_status("Сначала укажи правильную область", error=True)
            return
        r = self._region
        try:
            if self._source_kind == "screen":
                source = ScreenSource(r.x, r.y, r.w, r.h, fps=self._capture_fps)
            else:
                source = DemoSource(r.w, r.h, fps=self._capture_fps)
            self.engine = TriggerEngine(source, self.detector, self.mouse,
                                        toggle_key=self._hotkey, arm_mode=self._arm_mode)
        except Exception as e:  # noqa: BLE001
            self._set_status(f"Не запустилось: {e}", error=True)
            return
        self.detector.reset()
        self._log.clear()
        self._log_seen = 0
        self.engine.start()
        self._running = True
        key = self._hotkey.upper()
        how = f"{key} — вкл/выкл" if self._arm_mode == ARM_TOGGLE else f"держи {key}"
        self._set_status(f"Захват {r.w}×{r.h} @ {r.x},{r.y} ({self._source_kind}).  {how}")

    @Slot()
    def stop(self) -> None:
        if self.engine is not None:
            self.engine.stop()
            self.engine = None
        if self._running:
            self._running = False
            self._armed = False
            self._set_status("Остановлено")

    @Slot()
    def toggleArmed(self) -> None:
        if self.engine is not None:
            self.engine.armed = not self.engine.armed
            self._refresh()

    @Slot(int)
    def testClick(self, seconds: int) -> None:
        """Клик через N секунд — успеть навести курсор/переключиться в игру."""
        self._test_countdown = max(1, int(seconds))
        self._test_timer.start(1000)
        self.statusChanged.emit()

    @Slot()
    def cancelTestClick(self) -> None:
        self._test_timer.stop()
        self._test_countdown = 0
        self.statusChanged.emit()

    @Slot()
    def saveConfig(self) -> None:
        self._save_config()
        self._set_status(f"Настройки сохранены: {CONFIG_PATH}")

    # ================================================================ internals
    def _parse_region(self) -> None:
        try:
            self._region = parse_region(self._region_text, self._screen_w, self._screen_h)
            self._region_ok = True
            self._region_info = self._region.describe()
        except ValueError as e:
            self._region = None
            self._region_ok = False
            self._region_info = str(e)
        self.regionChanged.emit()

    def _apply_mouse(self) -> None:
        self.mouse.button = self._button
        self.mouse.hold_ms = float(self._hold_ms)
        self.mouse.min_interval_ms = float(self._min_interval)
        self.mouse.dry_run = bool(self._dry_run)

    def _apply_engine(self) -> None:
        try:
            parse_key(self._hotkey)
            self._hotkey_error = ""
        except ValueError as e:
            self._hotkey_error = str(e)
        self.settingsChanged.emit()
        if self.engine is not None:
            self.engine.arm_mode = self._arm_mode
            if not self._hotkey_error:
                self.engine.set_toggle_key(self._hotkey)

    def _reset_detector(self) -> None:
        # сброс должен произойти в потоке движка, а не посреди обработки кадра
        if self.engine is not None and self.engine.running:
            self.engine.request_reset()
        else:
            self.detector.reset(keep_stats=True)

    def _test_tick(self) -> None:
        self._test_countdown -= 1
        if self._test_countdown <= 0:
            self._test_timer.stop()
            self._test_countdown = 0
            ok = self.mouse.click_async()
            self._push_log("тест-клик " + ("отправлен" if ok else "не отправлен")
                           + (" (dry-run)" if self.mouse.dry_run else ""))
        self.statusChanged.emit()

    def _refresh(self) -> None:
        eng = self.engine
        if eng is None:
            return
        snap = eng.snapshot()

        if snap.running != self._running or snap.armed != self._armed:
            was_armed = self._armed
            self._running, self._armed = snap.running, snap.armed
            if not snap.running and snap.error:
                self._set_status(snap.error, error=True)
            self.statusChanged.emit()
            if was_armed != snap.armed:
                self.statusChanged.emit()

        new_events = [ev for ev in snap.events if ev.n > self._log_seen]
        if new_events:
            self._log_seen = new_events[-1].n
        for ev in new_events:
            self._push_log(f"{ev.t:8.2f}s  {EVENT_RU.get(ev.kind, ev.kind):<16} {ev.text}")
            if ev.kind in ("click", "dry"):
                self.clicked.emit()

        if snap.frame is None or snap.frames == self._frame_id:
            self.frameChanged.emit()
            return
        res = snap.result
        self.provider.set("live", snap.frame)
        self.provider.set("mask", mask_image(res, snap.frame.shape, self.detector.config.downscale))
        self._frame_id = snap.frames
        self._fps, self._proc_ms = snap.fps, snap.proc_ms
        self._fires, self._clicks = snap.fires, snap.clicks
        if res is not None:
            self._state = STATE_RU[res.state]
            self._zone_pct = res.zone_ratio * 100
            self._ring_pct = res.ring_ratio * 100
            self._motion = res.motion
            self._shift = f"{res.camera_shift[0]}, {res.camera_shift[1]}"
        self.frameChanged.emit()

    def _push_log(self, line: str) -> None:
        self._log.insert(0, line)
        del self._log[60:]

    def _set_status(self, text: str, error: bool = False) -> None:
        self._status = text
        self._error = text if error else ""
        self.statusChanged.emit()

    # ---------------------------------------------------------------- config file
    _SAVED = ["_region_text", "_capture_fps", "_source_kind", "_arm_mode", "_hotkey", "_button",
              "_hold_ms", "_min_interval", "_dry_run", "_show_overlay"]

    def _save_config(self) -> None:
        data = {k.lstrip("_"): getattr(self, k) for k in self._SAVED}
        data["detector"] = self._settings.as_dict()
        CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
        CONFIG_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    def _load_config(self) -> None:
        try:
            data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        for k in self._SAVED:
            if k.lstrip("_") in data:
                setattr(self, k, type(getattr(self, k))(data[k.lstrip("_")]))
        if self._source_kind == "screen" and not ScreenSource.available():
            self._source_kind = "demo"
        self._settings.load_dict(data.get("detector", {}))

    def shutdown(self) -> None:
        self._test_timer.stop()
        self.stop()
        try:
            self._save_config()
        except OSError:
            pass
        self.mouse.close()
