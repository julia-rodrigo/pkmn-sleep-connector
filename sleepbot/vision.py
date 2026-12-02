"""Find buttons on screen by matching small template images."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np


@dataclass
class Match:
    name: str
    x: int  # centre x in screen pixels
    y: int  # centre y in screen pixels
    score: float


class Templates:
    """Loads `<name>.png` files from a folder and finds them in screenshots."""

    def __init__(self, folder: str | Path, threshold: float = 0.85):
        self.folder = Path(folder)
        self.threshold = threshold
        self._cache: dict[str, np.ndarray] = {}

    def path(self, name: str) -> Path:
        return self.folder / f"{name}.png"

    def has(self, name: str) -> bool:
        return name in self._cache or self.path(name).exists()

    def get(self, name: str) -> np.ndarray:
        if name not in self._cache:
            img = cv2.imread(str(self.path(name)), cv2.IMREAD_COLOR)
            if img is None:
                raise FileNotFoundError(f"Template '{name}' not found at {self.path(name)}")
            self._cache[name] = img
        return self._cache[name]

    def add(self, name: str, img: np.ndarray) -> None:
        """Register a template in memory (used by tests)."""
        self._cache[name] = img

    def find(self, screen: np.ndarray, name: str) -> Match | None:
        tpl = self.get(name)
        th, tw = tpl.shape[:2]
        sh, sw = screen.shape[:2]
        if th > sh or tw > sw:
            return None
        result = cv2.matchTemplate(screen, tpl, cv2.TM_CCOEFF_NORMED)
        _, score, _, (x, y) = cv2.minMaxLoc(result)
        if score < self.threshold:
            return None
        return Match(name, x + tw // 2, y + th // 2, float(score))

    def find_first(self, screen: np.ndarray, names: list[str]) -> Match | None:
        """Return the first template (in priority order) that is visible."""
        for name in names:
            if not self.has(name):
                continue
            m = self.find(screen, name)
            if m:
                return m
        return None
