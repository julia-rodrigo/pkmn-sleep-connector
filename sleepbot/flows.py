"""A tiny "look at the screen, tap the right button" loop."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Protocol

import cv2
import numpy as np

from .vision import Templates

log = logging.getLogger("sleepbot")


class Screen(Protocol):
    def screenshot(self) -> np.ndarray: ...
    def tap(self, x: int, y: int) -> None: ...
    def launch(self, package: str) -> None: ...
    def wake_screen(self) -> None: ...


@dataclass
class Flow:
    name: str
    tap: list[str]                      # buttons to press, highest priority first
    done: list[str]                     # seeing any of these means the flow finished
    launch_app: bool = False            # open Pokémon Sleep first
    max_steps: int = 60                 # hard cap on taps, so it can never run forever
    idle_limit: int = 8                 # give up after this many screenshots with nothing recognised
    delay: float = 1.5                  # seconds to wait after each tap / screenshot


@dataclass
class FlowResult:
    ok: bool
    taps: list[str]
    reason: str


def run_flow(
    flow: Flow,
    device: Screen,
    templates: Templates,
    package: str,
    debug_dir: Path | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> FlowResult:
    log.info("Running flow '%s'", flow.name)
    if flow.launch_app:
        device.wake_screen()
        device.launch(package)
        sleep(max(flow.delay, 4.0))  # the app takes a moment to start

    taps: list[str] = []
    idle = 0
    screen = None
    for _ in range(flow.max_steps):
        screen = device.screenshot()

        done = templates.find_first(screen, flow.done)
        if done:
            log.info("Flow '%s' finished (saw '%s')", flow.name, done.name)
            return FlowResult(True, taps, f"saw {done.name}")

        match = templates.find_first(screen, flow.tap)
        if match:
            idle = 0
            log.info("  tap %-20s at (%d, %d)  score=%.2f", match.name, match.x, match.y, match.score)
            device.tap(match.x, match.y)
            taps.append(match.name)
        else:
            idle += 1
            log.debug("  nothing recognised (%d/%d)", idle, flow.idle_limit)
            if idle >= flow.idle_limit:
                _save_debug(debug_dir, flow.name, screen)
                return FlowResult(False, taps, "nothing recognised on screen")
        sleep(flow.delay)

    _save_debug(debug_dir, flow.name, screen)
    return FlowResult(False, taps, f"hit max_steps ({flow.max_steps})")


def _save_debug(debug_dir: Path | None, name: str, screen: np.ndarray | None) -> None:
    if debug_dir is None or screen is None:
        return
    debug_dir.mkdir(parents=True, exist_ok=True)
    path = debug_dir / f"{time.strftime('%Y%m%d-%H%M%S')}-{name}.png"
    cv2.imwrite(str(path), screen)
    log.warning("Saved the screen it got stuck on to %s", path)
