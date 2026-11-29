import ctypes
import time

import pytest

from src.hotkeys import EdgeDetector, parse_key
from src.region import Region, parse_region
from src.user_io import INPUT, DryRunBackend, Mouse

W, H = 1920, 1080


# ------------------------------------------------------------------ region
@pytest.mark.parametrize("text, expected", [
    ("100,200,400,300", Region(100, 200, 400, 300)),
    ("100 200 400 300", Region(100, 200, 400, 300)),
    (" 100; 200; 400; 300 ", Region(100, 200, 400, 300)),
    ("400x300+100+200", Region(100, 200, 400, 300)),
    ("400 x 300 +100 +200", Region(100, 200, 400, 300)),
    ("100,200-500,500", Region(100, 200, 400, 300)),
    ("500,500 - 100,200", Region(100, 200, 400, 300)),
    ("center 200x100", Region(860, 490, 200, 100)),
    ("Center 200", Region(860, 440, 200, 200)),
    ("центр 200х200", Region(860, 440, 200, 200)),   # кириллица
    ("200x200", Region(860, 440, 200, 200)),
    ("full", Region(0, 0, W, H)),
])
def test_parse_region(text, expected):
    assert parse_region(text, W, H) == expected


def test_parse_region_clamps_to_screen():
    assert parse_region("1800,1000,400,300", W, H) == Region(1800, 1000, 120, 80)
    assert parse_region("-50,0,100,100", W, H) == Region(0, 0, 50, 100)


@pytest.mark.parametrize("bad", ["", "abc", "1,2,3", "100,100,4,4"])
def test_parse_region_errors(bad):
    with pytest.raises(ValueError):
        parse_region(bad, W, H)


def test_parse_region_strict():
    with pytest.raises(ValueError):
        parse_region("1800,1000,400,300", W, H, clamp=False)


# ------------------------------------------------------------------ keys
def test_parse_key():
    assert parse_key("F8") == 0x77
    assert parse_key("f1") == 0x70
    assert parse_key("mouse5") == 0x06
    assert parse_key("q") == ord("Q")
    assert parse_key("0x75") == 0x75
    with pytest.raises(ValueError):
        parse_key("nope")


def test_edge_detector():
    e = EdgeDetector()
    assert [e.pressed(x) for x in (False, True, True, False, True)] == [False, True, False, False, True]


# ------------------------------------------------------------------ mouse
def test_input_struct_layout_matches_win64():
    assert ctypes.sizeof(INPUT) == 40


def test_click_press_hold_release():
    be = DryRunBackend()
    m = Mouse(be, hold_ms=25)
    assert m.click()
    (t0, a, b0), (t1, c, b1) = be.events
    assert (a, c, b0, b1) == ("down", "up", "left", "left")
    assert 0.024 <= t1 - t0 < 0.04
    assert m.stats.clicks == 1


def test_click_buttons_and_validation():
    be = DryRunBackend()
    m = Mouse(be, hold_ms=0)
    m.click("right")
    assert [e[1:] for e in be.events] == [("down", "right"), ("up", "right")]
    with pytest.raises(ValueError):
        m.click("side")


def test_dry_run_sends_nothing():
    be = DryRunBackend()
    m = Mouse(be, hold_ms=0, dry_run=True)
    m.click()
    assert be.events == [] and m.stats.simulated == 1 and m.stats.clicks == 0


def test_min_interval():
    m = Mouse(DryRunBackend(), hold_ms=0, min_interval_ms=50)
    assert m.click()
    assert not m.click()
    time.sleep(0.06)
    assert m.click()
    assert m.stats.clicks == 2 and m.stats.skipped_rate == 1


def test_click_async_does_not_block_and_drops_when_busy():
    m = Mouse(DryRunBackend(), hold_ms=40)
    t = time.perf_counter()
    assert m.click_async()
    assert (time.perf_counter() - t) < 0.01
    time.sleep(0.005)                      # первый клик уже держит кнопку
    assert m.click_async()                 # встаёт в очередь (одно место)
    assert not m.click_async()             # очередь занята — пропуск
    m.wait_idle()
    assert m.stats.clicks == 2 and m.stats.skipped_busy == 1
    m.close()


class _FailingDown(DryRunBackend):
    def down(self, button):
        raise OSError(5, "denied")


def test_errors_are_counted_not_raised():
    m = Mouse(_FailingDown(), hold_ms=0)
    assert not m.click()
    assert m.stats.errors == 1 and "denied" in m.stats.last_error


def test_button_released_on_close():
    be = DryRunBackend()
    m = Mouse(be)
    m.press()
    m.close()
    assert [e[1] for e in be.events] == ["down", "up"]


def test_hold_context_releases_on_exception():
    be = DryRunBackend()
    m = Mouse(be)
    with pytest.raises(RuntimeError):
        with m.hold():
            raise RuntimeError
    assert [e[1] for e in be.events] == ["down", "up"]
