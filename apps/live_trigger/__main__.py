"""
Live Trigger — захват области экрана, детекция движения у прицела и клик мышью.

    python -m apps.live_trigger                          # область из сохранённых настроек
    python -m apps.live_trigger "center 200x200"         # область текстом
    python -m apps.live_trigger "860,440,200,200" --start
    python -m apps.live_trigger --demo --start           # без wincam, синтетический источник

Настройки сохраняются в ~/.triggerbot/live_trigger.json при выходе.
"""
import sys
from pathlib import Path

from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuickControls2 import QQuickStyle

from apps.live_trigger.backend import LiveTriggerBackend
from src.qt_utils import FrameProvider


def main() -> int:
    QQuickStyle.setStyle("Fusion")
    app = QGuiApplication(sys.argv)

    provider = FrameProvider()
    backend = LiveTriggerBackend(provider, parent=app)
    regions = [a for a in sys.argv[1:] if not a.startswith("-")]
    if regions:
        backend.regionText = " ".join(regions)
    if "--demo" in sys.argv:
        backend.sourceKind = "demo"
    if "--dry" in sys.argv:
        backend.dryRun = True

    engine = QQmlApplicationEngine()
    engine.addImageProvider("frames", provider)
    engine.rootContext().setContextProperty("backend", backend)
    engine.load(Path(__file__).with_name("LiveTrigger.qml"))
    if not engine.rootObjects():
        return 1
    if "--start" in sys.argv:
        backend.start()

    app.aboutToQuit.connect(backend.shutdown)   # отпустить кнопки, сохранить настройки
    code = app.exec()
    del engine
    return code


if __name__ == "__main__":
    sys.exit(main())
