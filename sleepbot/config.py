from __future__ import annotations

import tomllib
from dataclasses import dataclass, fields
from datetime import time as dtime
from pathlib import Path

from .flows import Flow

DEFAULT_PACKAGE = "jp.pokemon.pokemonsleep"


@dataclass
class Config:
    serial: str | None
    package: str
    template_dir: Path
    threshold: float
    debug_dir: Path
    bedtime: dtime | None
    wake_time: dtime | None
    flows: dict[str, Flow]


def _parse_time(value: str | None) -> dtime | None:
    if not value:
        return None
    h, m = value.split(":")
    return dtime(int(h), int(m))


def load(path: str | Path) -> Config:
    path = Path(path)
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    base = path.parent

    device = data.get("device", {})
    tpl = data.get("templates", {})
    sched = data.get("schedule", {})

    allowed = {f.name for f in fields(Flow)} - {"name"}
    flows: dict[str, Flow] = {}
    for name, spec in data.get("flows", {}).items():
        unknown = set(spec) - allowed
        if unknown:
            raise ValueError(f"Unknown keys in [flows.{name}]: {', '.join(sorted(unknown))}")
        flows[name] = Flow(name=name, **spec)

    return Config(
        serial=device.get("serial") or None,
        package=device.get("package", DEFAULT_PACKAGE),
        template_dir=base / tpl.get("folder", "templates"),
        threshold=float(tpl.get("threshold", 0.85)),
        debug_dir=base / data.get("debug_dir", "debug"),
        bedtime=_parse_time(sched.get("bedtime")),
        wake_time=_parse_time(sched.get("wake")),
        flows=flows,
    )
