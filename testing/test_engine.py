import time

from src.hotkeys import KeyReader, parse_key
from src.processing import MotionConfig, MotionDetector
from src.sources import StaticScene, make_background
from src.trigger_engine import ARM_HOLD, TriggerEngine
from src.user_io import DryRunBackend, Mouse


class SceneSource:
    """Источник для тестов: каждые `period` кадров цель пробегает через прицел."""

    def __init__(self, period=40, fps=500):
        self.sc = StaticScene(make_background(640, 400, seed=2), 160, 160)
        self.sc.move_roi(240, 120)
        self.i = 0
        self.period = period
        self.dt = 1 / fps

    def start(self):
        return self

    def stop(self):
        pass

    def read(self, timeout=None):
        time.sleep(self.dt)
        sc, sp = self.sc, self.sc.sprite
        sw, sh = sp.size
        k = self.i % self.period
        self.i += 1
        sp.visible = True
        sp.y = sc.crosshair[1] - sh * 0.4
        sp.x = sc.roi_x - sw + k * 12
        return sc.render_roi()


class FakeKeys(KeyReader):
    def __init__(self):
        super().__init__()
        self.down = set()
        self.set_fake(lambda vk: vk in self.down)


def _engine(**kw):
    be = DryRunBackend()
    mouse = Mouse(be, hold_ms=1)
    keys = FakeKeys()
    det = MotionDetector(MotionConfig(cooldown_ms=50))
    eng = TriggerEngine(SceneSource(), det, mouse, keys=keys, **kw)
    return eng, be, keys


def _wait(cond, timeout=3.0):
    end = time.perf_counter() + timeout
    while not cond() and time.perf_counter() < end:
        time.sleep(0.005)
    return cond()


def test_not_armed_detects_but_does_not_click():
    eng, be, _ = _engine()
    eng.start()
    assert _wait(lambda: eng.snapshot().fires >= 2)
    eng.stop()
    assert be.events == []
    assert eng.snapshot().clicks == 0


def test_armed_clicks():
    eng, be, _ = _engine()
    eng.start()
    eng.armed = True
    assert _wait(lambda: eng.snapshot().clicks >= 2)
    eng.stop()
    eng.mouse.wait_idle()
    downs = [e for e in be.events if e[1] == "down"]
    ups = [e for e in be.events if e[1] == "up"]
    assert len(downs) >= 2 and len(downs) == len(ups)
    assert any(ev.kind == "click" for ev in eng.snapshot().events)


def test_toggle_hotkey():
    eng, _, keys = _engine(toggle_key="F8")
    eng.start()
    vk = parse_key("F8")
    keys.down.add(vk)
    assert _wait(lambda: eng.armed)
    keys.down.clear()
    time.sleep(0.05)
    assert eng.armed                      # отпустили — остаётся включённым
    keys.down.add(vk)
    assert _wait(lambda: not eng.armed)   # второе нажатие — выключили
    eng.stop()


def test_hold_mode():
    eng, be, keys = _engine(toggle_key="mouse5", arm_mode=ARM_HOLD)
    eng.start()
    time.sleep(0.15)
    assert not eng.armed and be.events == []
    keys.down.add(parse_key("mouse5"))
    assert _wait(lambda: eng.snapshot().clicks >= 1)
    keys.down.clear()
    assert _wait(lambda: not eng.armed)
    eng.stop()


def test_stop_disarms_and_reports_fps():
    eng, _, _ = _engine()
    eng.start()
    eng.armed = True
    assert _wait(lambda: eng.snapshot().frames > 30)
    snap = eng.snapshot()
    assert snap.fps > 50 and snap.proc_ms > 0
    eng.stop()
    assert not eng.armed and not eng.running


def test_source_error_is_reported():
    class Broken(SceneSource):
        def read(self, timeout=None):
            raise RuntimeError("камера отвалилась")

    eng = TriggerEngine(Broken(), MotionDetector(), Mouse(DryRunBackend()), keys=FakeKeys())
    eng.start()
    assert _wait(lambda: not eng.running)
    assert "камера отвалилась" in eng.snapshot().error
