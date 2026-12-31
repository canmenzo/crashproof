"""The unattended loop: one pass after another, inside a daily budget, until a STOP file appears.

    uv run crashproof run

It is not installed as a service. Start it by hand, stop it by creating a file
named STOP in the project folder. State lives on disk, so starting it again
continues the unfinished pass.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import IO, Any

from crashproof import ledger
from crashproof.ledger import RESULTS, ROOT
from crashproof.mac import MacUnavailable
from crashproof.model import ModelUnavailable
from crashproof.pipeline import Config, run_pass
from crashproof.scope import all_targets, load_target
from crashproof.verify import MACHINE_CHECKED

STOP = ROOT / "STOP"
FIRST_BACKOFF = 60
LONGEST_BACKOFF = 3600


class Stopped(Exception):
    """The STOP file exists."""


class OverBudget(Exception):
    """Today's cap on model calls or on working time is used up."""


def hold_lock(path: Path) -> IO[str]:
    """Take the run lock or exit. The lock goes away with the process, so a crash leaves nothing stale."""
    path.parent.mkdir(exist_ok=True)
    handle = open(path, "a+", encoding="utf-8")
    try:
        if sys.platform == "win32":
            import msvcrt

            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        raise SystemExit("another crashproof run holds the lock") from None
    return handle


def check(cfg: Config) -> None:
    """Called before every stage. Raises when the loop has to stop or wait."""
    if STOP.exists():
        raise Stopped
    calls, seconds = ledger.today()
    if calls >= cfg.model_calls_per_day or seconds >= cfg.wall_minutes_per_day * 60:
        raise OverBudget


def next_pass(targets: list[str], root: Path) -> tuple[str, Path]:
    """The unfinished pass if there is one, else a new pass for the target that has had the fewest."""
    finished = {}
    for name in targets:
        passes = sorted(p for p in (root / name).glob("*") if p.is_dir())
        for folder in passes:
            if not (folder / "done.json").exists():
                return name, folder
        finished[name] = len(passes)
    name = min(targets, key=lambda n: (finished[n], n))
    return name, root / name / f"{finished[name] + 1:04d}"


def totals(root: Path) -> dict[str, int]:
    count = {"passes": 0, "claims": 0, "proven_claims": 0, "findings": 0, "machine_checked": 0, "reports_waiting": 0}
    for done in root.glob("*/*/done.json"):
        folder = done.parent
        count["passes"] += 1
        count["reports_waiting"] += len(list(folder.glob("report-*.md")))
        if (folder / "proof.json").exists():
            proof = json.loads((folder / "proof.json").read_text(encoding="utf-8"))
            count["claims"] += len(proof["claims"])
            count["proven_claims"] += sum(c["proven"] for c in proof["claims"])
            count["findings"] += len(proof["findings"])
        for path in folder.glob("verify-*.json"):
            count["machine_checked"] += json.loads(path.read_text(encoding="utf-8"))["verdict"] == MACHINE_CHECKED
    return count


def write_status(cfg: Config, state: str, **fields: Any) -> None:
    calls, seconds = ledger.today()
    status = {
        "state": state,
        "updated": time.strftime("%Y-%m-%d %H:%M:%S"),
        "model_calls_today": calls,
        "model_calls_cap": cfg.model_calls_per_day,
        "minutes_today": round(seconds / 60, 1),
        "minutes_cap": cfg.wall_minutes_per_day,
        "totals": totals(RESULTS / "passes"),
        **fields,
    }
    RESULTS.mkdir(exist_ok=True)
    tmp = RESULTS / "status.tmp"
    tmp.write_text(json.dumps(status, indent=1), encoding="utf-8")
    tmp.replace(RESULTS / "status.json")


def wait(seconds: float) -> None:
    """Sleep, but wake up within 5 seconds of a STOP file."""
    end = time.monotonic() + seconds
    while time.monotonic() < end and not STOP.exists():
        time.sleep(min(5.0, max(0.0, end - time.monotonic())))


def seconds_to_midnight() -> float:
    now = time.localtime()
    return 86400 - (now.tm_hour * 3600 + now.tm_min * 60 + now.tm_sec) + 5


def run(cfg: Config) -> None:
    lock = hold_lock(RESULTS / "run.lock")
    # Without a list in the config the loop patches only training targets, never third party code.
    targets = [load_target(name).name for name in cfg.targets] or [n for n in all_targets() if load_target(n).kind == "training"]
    backoff = FIRST_BACKOFF
    try:
        while True:
            name, out = next_pass(targets, RESULTS / "passes")

            def before(stage: str, name: str = name) -> None:
                check(cfg)
                write_status(cfg, "working", target=name, stage=stage)

            try:
                check(cfg)
                run_pass(load_target(name), out, cfg, before)
                backoff = FIRST_BACKOFF
            except Stopped:
                write_status(cfg, "stopped by STOP file")
                return
            except OverBudget:
                write_status(cfg, "daily budget used, waiting for tomorrow")
                wait(seconds_to_midnight())
            except (ModelUnavailable, MacUnavailable) as err:
                write_status(cfg, "backing off", error=str(err), retry_in_seconds=backoff)
                wait(backoff)
                backoff = min(backoff * 2, LONGEST_BACKOFF)
            except Exception as err:  # a broken pass must not block the other targets
                out.mkdir(parents=True, exist_ok=True)
                (out / "done.json").write_text(json.dumps({"target": name, "error": repr(err)}), encoding="utf-8")
                write_status(cfg, "working", last_error=f"{name}: {err!r}")
    finally:
        lock.close()
