from datetime import datetime
from datetime import time as dtime
from pathlib import Path

import numpy as np
import pytest

from sleepbot import config as config_mod
from sleepbot.cli import next_occurrence
from sleepbot.flows import Flow, run_flow
from sleepbot.vision import Templates

W, H = 400, 800


def button(seed: int, w: int = 60, h: int = 30) -> np.ndarray:
    rng = np.random.default_rng(seed)
    return rng.integers(0, 255, (h, w, 3), dtype=np.uint8)


def screen_with(*items: tuple[np.ndarray, int, int]) -> np.ndarray:
    img = np.full((H, W, 3), 230, np.uint8)
    for tpl, x, y in items:
        h, w = tpl.shape[:2]
        img[y : y + h, x : x + w] = tpl
    return img


class FakePhone:
    """Shows a fixed sequence of screens; each tap advances to the next one."""

    def __init__(self, screens, buttons):
        self.screens = screens
        self.buttons = buttons  # screen index -> (x, y, w, h) of the "correct" button
        self.i = 0
        self.taps = []
        self.launched = None

    def screenshot(self):
        return self.screens[min(self.i, len(self.screens) - 1)]

    def tap(self, x, y):
        self.taps.append((x, y))
        bx, by, bw, bh = self.buttons.get(self.i, (-1, -1, 0, 0))
        if bx <= x < bx + bw and by <= y < by + bh:
            self.i += 1

    def launch(self, package):
        self.launched = package

    def wake_screen(self):
        pass


@pytest.fixture
def tpls():
    t = Templates("/nonexistent")
    t.add("next", button(1))
    t.add("give_biscuits", button(2))
    t.add("home", button(3, 80, 40))
    return t


def test_catch_flow_taps_through_to_home(tpls):
    nxt, give, home = tpls.get("next"), tpls.get("give_biscuits"), tpls.get("home")
    screens = [
        screen_with((give, 170, 600)),
        screen_with((nxt, 300, 700)),
        screen_with((home, 10, 10)),
    ]
    phone = FakePhone(screens, {0: (170, 600, 60, 30), 1: (300, 700, 60, 30)})
    flow = Flow("catch", tap=["next", "give_biscuits"], done=["home"], launch_app=True)

    result = run_flow(flow, phone, tpls, "pkg", sleep=lambda s: None)

    assert result.ok
    assert result.taps == ["give_biscuits", "next"]
    assert phone.taps == [(200, 615), (330, 715)]  # centres of the buttons
    assert phone.launched == "pkg"


def test_gives_up_on_unknown_screen(tpls, tmp_path):
    phone = FakePhone([screen_with()], {})
    flow = Flow("catch", tap=["next"], done=["home"], idle_limit=3)

    result = run_flow(flow, phone, tpls, "pkg", debug_dir=tmp_path, sleep=lambda s: None)

    assert not result.ok
    assert phone.taps == []
    assert len(list(tmp_path.glob("*.png"))) == 1  # stuck screen saved for debugging


def test_max_steps_stops_a_tap_loop(tpls):
    nxt = tpls.get("next")
    phone = FakePhone([screen_with((nxt, 0, 0))], {})  # tapping never changes the screen
    flow = Flow("catch", tap=["next"], done=["home"], max_steps=5)

    result = run_flow(flow, phone, tpls, "pkg", sleep=lambda s: None)

    assert not result.ok and len(phone.taps) == 5


def test_missing_template_files_are_skipped(tpls):
    phone = FakePhone([screen_with((tpls.get("home"), 0, 0))], {})
    flow = Flow("x", tap=["not_captured_yet"], done=["also_missing", "home"])
    assert run_flow(flow, phone, tpls, "pkg", sleep=lambda s: None).ok


def test_example_config_loads():
    cfg = config_mod.load(Path(__file__).parent.parent / "config.example.toml")
    assert set(cfg.flows) == {"sleep", "wake", "catch"}
    assert cfg.flows["sleep"].launch_app
    assert cfg.bedtime == dtime(23, 0) and cfg.wake_time == dtime(7, 30)


def test_next_occurrence_rolls_to_tomorrow():
    now = datetime(2026, 1, 1, 23, 30)
    assert next_occurrence(dtime(7, 30), now) == datetime(2026, 1, 2, 7, 30)
    assert next_occurrence(dtime(23, 45), now) == datetime(2026, 1, 1, 23, 45)
