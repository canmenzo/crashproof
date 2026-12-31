"""Append-only log of every model call and every Mac job. The daily budget is counted from it."""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
lock = threading.Lock()


def log(kind: str, **fields: Any) -> None:
    RESULTS.mkdir(exist_ok=True)
    line = json.dumps({"day": time.strftime("%Y-%m-%d"), "time": time.strftime("%H:%M:%S"), "kind": kind, **fields})
    with lock, open(RESULTS / "ledger.jsonl", "a", encoding="utf-8") as f:
        f.write(line + "\n")


def today(path: Path | None = None) -> tuple[int, float]:
    """(model calls, seconds of work) logged today."""
    path = path or RESULTS / "ledger.jsonl"
    if not path.exists():
        return 0, 0.0
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    rows = [r for r in rows if r["day"] == time.strftime("%Y-%m-%d")]
    return sum(r["kind"] == "model" for r in rows), sum(float(r.get("seconds", 0)) for r in rows)
