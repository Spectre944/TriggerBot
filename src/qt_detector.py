"""Настройки MotionDetector как Qt-объект — общий для Motion Lab и Live Trigger."""
from __future__ import annotations

from typing import Callable, Optional

from PySide6.QtCore import Property, QObject, Signal, Slot

from .processing import MotionConfig, MotionDetector

# qt-имя -> (атрибут MotionConfig, тип)
_FIELDS = {
    "sensitivity": ("sensitivity", float),
    "zoneRadius": ("zone_radius", int),
    "minArea": ("min_area", float),
    "confirmFrames": ("confirm_frames", int),
    "fireDelayMs": ("fire_delay_ms", float),
    "cooldownMs": ("cooldown_ms", float),
    "rearmOnCalm": ("rearm_on_calm", bool),
    "compensateCamera": ("compensate_camera", bool),
    "ignoreCamera": ("ignore_camera_motion", bool),
    "cameraLimit": ("camera_limit", float),
    "downscale": ("downscale", int),
}


def _cfg_property(qt_name: str, notify):
    attr, typ = _FIELDS[qt_name]

    def getter(self):
        return getattr(self.detector.config, attr)

    def setter(self, value):
        value = typ(value)
        if getattr(self.detector.config, attr) == value:
            return
        setattr(self.detector.config, attr, value)
        if attr == "downscale" and self._on_reset:
            self._on_reset()      # другой размер маски — надо начать заново
        self.changed.emit()

    return Property(typ, getter, setter, notify=notify)


class DetectorSettings(QObject):
    changed = Signal()

    def __init__(self, detector: MotionDetector, on_reset: Optional[Callable[[], None]] = None,
                 parent=None):
        super().__init__(parent)
        self.detector = detector
        self._on_reset = on_reset or (lambda: detector.reset(keep_stats=True))

    # Qt-свойства должны существовать в момент создания класса — объявляем явно
    sensitivity = _cfg_property("sensitivity", changed)
    zoneRadius = _cfg_property("zoneRadius", changed)
    minArea = _cfg_property("minArea", changed)
    confirmFrames = _cfg_property("confirmFrames", changed)
    fireDelayMs = _cfg_property("fireDelayMs", changed)
    cooldownMs = _cfg_property("cooldownMs", changed)
    rearmOnCalm = _cfg_property("rearmOnCalm", changed)
    compensateCamera = _cfg_property("compensateCamera", changed)
    ignoreCamera = _cfg_property("ignoreCamera", changed)
    cameraLimit = _cfg_property("cameraLimit", changed)
    downscale = _cfg_property("downscale", changed)
    pixelThreshold = Property(int, lambda s: s.detector.config.pixel_threshold, notify=changed)

    @Slot()
    def resetDefaults(self) -> None:
        d = MotionConfig()
        for qt_name, (attr, _t) in _FIELDS.items():
            self.setProperty(qt_name, getattr(d, attr))

    def as_dict(self) -> dict:
        return {qt: getattr(self.detector.config, attr) for qt, (attr, _t) in _FIELDS.items()}

    def load_dict(self, data: dict) -> None:
        for qt, value in data.items():
            if qt in _FIELDS:
                self.setProperty(qt, value)
