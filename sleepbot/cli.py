"""Command line entry point: `python -m sleepbot <command>`."""

from __future__ import annotations

import argparse
import logging
import time
from datetime import datetime, timedelta
from datetime import time as dtime
from pathlib import Path

import cv2

from . import config as config_mod
from .adb import AdbError, Device
from .flows import run_flow
from .vision import Templates

log = logging.getLogger("sleepbot")


def _device(cfg) -> Device:
    return Device(cfg.serial)


def _templates(cfg) -> Templates:
    return Templates(cfg.template_dir, cfg.threshold)


def cmd_screenshot(cfg, args) -> int:
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    img = _device(cfg).screenshot()
    cv2.imwrite(str(out), img)
    h, w = img.shape[:2]
    print(f"Saved {w}x{h} screenshot to {out}")
    return 0


def cmd_crop(cfg, args) -> int:
    img = cv2.imread(args.source) if args.source else _device(cfg).screenshot()
    if img is None:
        print(f"Could not read {args.source}")
        return 1
    x, y, w, h = (int(v) for v in args.box.split(","))
    crop = img[y : y + h, x : x + w]
    if crop.size == 0:
        print("That box is outside the image.")
        return 1
    cfg.template_dir.mkdir(parents=True, exist_ok=True)
    out = cfg.template_dir / f"{args.name}.png"
    cv2.imwrite(str(out), crop)
    print(f"Saved template '{args.name}' ({w}x{h}) to {out}")
    return 0


def cmd_find(cfg, args) -> int:
    img = cv2.imread(args.source) if args.source else _device(cfg).screenshot()
    tpls = _templates(cfg)
    names = args.names or sorted(p.stem for p in cfg.template_dir.glob("*.png"))
    for name in names:
        tpls.threshold = 0.0  # show the best score even below the threshold
        m = tpls.find(img, name)
        ok = m and m.score >= cfg.threshold
        print(f"{'FOUND' if ok else 'no   '}  {name:22} score={m.score if m else 0:.2f}"
              + (f"  at ({m.x}, {m.y})" if ok else ""))
    return 0


def cmd_check(cfg, args) -> int:
    tpls = _templates(cfg)
    missing = 0
    for flow in cfg.flows.values():
        print(f"[{flow.name}]")
        for name in dict.fromkeys(flow.tap + flow.done):
            have = tpls.has(name)
            missing += not have
            print(f"  {'ok     ' if have else 'MISSING'}  {name}")
    if missing:
        print(f"\n{missing} template(s) missing. Optional tap buttons can stay missing; "
              "every flow needs at least one 'done' template.")
    return 0


def run_named(cfg, name: str) -> bool:
    flow = cfg.flows.get(name)
    if flow is None:
        log.error("No [flows.%s] section in config", name)
        return False
    result = run_flow(flow, _device(cfg), _templates(cfg), cfg.package, cfg.debug_dir)
    log.info("%s: %s after %d tap(s) (%s)", name, "OK" if result.ok else "FAILED",
             len(result.taps), result.reason)
    return result.ok


def cmd_flow(cfg, args) -> int:
    ok = True
    for name in args.flows:
        ok = run_named(cfg, name) and ok
    return 0 if ok else 1


def next_occurrence(t: dtime, now: datetime) -> datetime:
    when = now.replace(hour=t.hour, minute=t.minute, second=0, microsecond=0)
    return when if when > now else when + timedelta(days=1)


def cmd_run(cfg, args) -> int:
    jobs = []
    if cfg.bedtime:
        jobs.append((cfg.bedtime, ["sleep"]))
    if cfg.wake_time:
        jobs.append((cfg.wake_time, ["wake", "catch"]))
    if not jobs:
        print("Set bedtime and/or wake under [schedule] in your config.")
        return 1

    log.info("Scheduler started. Ctrl+C to stop.")
    while True:
        now = datetime.now()
        when, flows = min(((next_occurrence(t, now), f) for t, f in jobs), key=lambda j: j[0])
        log.info("Next: %s at %s", " + ".join(flows), when.strftime("%a %H:%M"))
        time.sleep(max(0, (when - datetime.now()).total_seconds()))
        for name in flows:
            if name not in cfg.flows:
                continue
            try:
                if not run_named(cfg, name):
                    break  # don't run "catch" if "wake" didn't work
            except AdbError as e:
                log.error("ADB problem: %s", e)
                break
        time.sleep(61)  # don't fire the same job twice in one minute


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="sleepbot", description="Pokémon Sleep chores over ADB")
    p.add_argument("-c", "--config", default="config.toml")
    p.add_argument("-v", "--verbose", action="store_true")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("screenshot", help="save a screenshot from the phone")
    s.add_argument("out", nargs="?", default="screenshots/screen.png")
    s.set_defaults(func=cmd_screenshot)

    s = sub.add_parser("crop", help="cut a button out of a screenshot and save it as a template")
    s.add_argument("name")
    s.add_argument("--box", required=True, help="x,y,width,height in pixels")
    s.add_argument("--from", dest="source", help="screenshot file (default: take one now)")
    s.set_defaults(func=cmd_crop)

    s = sub.add_parser("find", help="show which templates are visible right now")
    s.add_argument("names", nargs="*")
    s.add_argument("--from", dest="source")
    s.set_defaults(func=cmd_find)

    s = sub.add_parser("check", help="list templates each flow needs")
    s.set_defaults(func=cmd_check)

    for name, helptext in [("sleep", "open the app and start sleep tracking"),
                           ("wake", "stop sleep tracking"),
                           ("catch", "tap through research and catch every Pokémon")]:
        s = sub.add_parser(name, help=helptext)
        s.set_defaults(func=cmd_flow, flows=[name])
    s = sub.add_parser("morning", help="wake + catch")
    s.set_defaults(func=cmd_flow, flows=["wake", "catch"])

    s = sub.add_parser("run", help="run sleep at bedtime and wake+catch in the morning, every day")
    s.set_defaults(func=cmd_run)

    args = p.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    if not Path(args.config).exists():
        print(f"Config '{args.config}' not found. Copy config.example.toml to config.toml first.")
        return 1
    cfg = config_mod.load(args.config)
    try:
        return args.func(cfg, args)
    except AdbError as e:
        print(f"ADB error: {e}")
        return 1
    except KeyboardInterrupt:
        return 130
