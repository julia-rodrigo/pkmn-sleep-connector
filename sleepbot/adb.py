"""Thin wrapper around the `adb` command line tool."""

from __future__ import annotations

import shutil
import subprocess

import cv2
import numpy as np


class AdbError(RuntimeError):
    pass


class Device:
    """An Android phone reachable over ADB (USB or `adb connect` over Wi-Fi)."""

    def __init__(self, serial: str | None = None, adb_path: str = "adb"):
        if shutil.which(adb_path) is None:
            raise AdbError(
                f"'{adb_path}' not found. Install Android platform-tools and make sure adb is on PATH."
            )
        self.serial = serial
        self.adb_path = adb_path

    def _cmd(self, *args: str) -> list[str]:
        cmd = [self.adb_path]
        if self.serial:
            cmd += ["-s", self.serial]
        return cmd + list(args)

    def _run(self, *args: str, timeout: float = 20) -> bytes:
        proc = subprocess.run(self._cmd(*args), capture_output=True, timeout=timeout)
        if proc.returncode != 0:
            raise AdbError(proc.stderr.decode(errors="replace").strip() or f"adb {' '.join(args)} failed")
        return proc.stdout

    def screenshot(self) -> np.ndarray:
        png = self._run("exec-out", "screencap", "-p")
        img = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_COLOR)
        if img is None:
            raise AdbError("Could not decode screenshot from device (is the screen on and the device authorised?)")
        return img

    def tap(self, x: int, y: int) -> None:
        self._run("shell", "input", "tap", str(int(x)), str(int(y)))

    def wake_screen(self) -> None:
        self._run("shell", "input", "keyevent", "KEYCODE_WAKEUP")

    def launch(self, package: str) -> None:
        self._run("shell", "monkey", "-p", package, "-c", "android.intent.category.LAUNCHER", "1")
