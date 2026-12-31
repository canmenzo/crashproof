"""One pass: scan, prove, patch, verify, bound, report for one target.

Every stage writes its result to a file in the pass folder. A pass that was
stopped half way picks up at the first stage whose file is missing.
"""

from __future__ import annotations

import json
import time
import tomllib
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import Any

from crashproof.bound import bound
from crashproof.fix import Fix, check_fix
from crashproof.ledger import ROOT
from crashproof.patch import patch
from crashproof.prove import prove
from crashproof.report import report
from crashproof.scan import scan
from crashproof.scope import Target
from crashproof.verify import MACHINE_CHECKED, REJECTED, verify


@dataclass(frozen=True)
class Config:
    scan_model: str = "sonnet"
    patch_model: str = "opus"
    bound_model: str = "opus"  # writes the CBMC proof harness. Empty turns the bound stage off.
    prove_fuzz_seconds: int = 20
    verify_fuzz_seconds: int = 20
    max_patches: int = 2
    model_calls_per_day: int = 60
    wall_minutes_per_day: int = 240
    targets: tuple[str, ...] = ()


def load_config(path: Path = ROOT / "crashproof.toml") -> Config:
    """Section names in the file are only for the reader: every key is a Config field, except in [mac], which mac.py reads."""
    data = tomllib.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    data.pop("mac", None)
    flat = {key: value for section in data.values() for key, value in section.items()}
    flat["targets"] = tuple(flat.get("targets", ()))
    return Config(**flat)


def run_pass(
    target: Target, out: Path, cfg: Config, before: Callable[[str], None] = lambda stage: None, start: Fix | None = None
) -> dict[str, Any]:
    """Runs what is left of a pass. before(stage) is called ahead of each stage and may raise to stop.

    With start, a published fix, the scan asks only about that fix.
    """
    out.mkdir(parents=True, exist_ok=True)

    def stage(name: str, work: Callable[[], dict[str, Any]]) -> dict[str, Any]:
        path = out / f"{name}.json"
        if path.exists():
            saved: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
            return saved
        before(name)
        start = time.monotonic()
        result = work()
        result["seconds"] = round(time.monotonic() - start, 1)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(result, indent=1), encoding="utf-8")
        tmp.replace(path)
        return result

    claims = stage("claims", lambda: scan(target, cfg.scan_model, start.text if start else ""))
    proof = stage("proof", lambda: prove(target, claims["claims"], cfg.prove_fuzz_seconds))
    seconds = claims["seconds"] + proof["seconds"]
    if start:
        seconds += stage("fix", partial(check_fix, target, start, proof))["seconds"]
    for i, finding in enumerate(proof["findings"][: cfg.max_patches]):
        fix = stage(f"patch-{i}", partial(patch, target, finding, cfg.patch_model))
        if fix["diff"]:
            crash_input = bytes.fromhex(finding["input_hex"])
            here = [frame["function"] for frame in finding["frames"][:1]]
            others = [f for f in proof["findings"] if f["frames"] and [f["frames"][0]["function"]] != here]
            elsewhere = frozenset(f["signature"] for f in others)
            seconds_and_rest = (cfg.verify_fuzz_seconds, elsewhere, finding.get("bits", 64))
            check = stage(f"verify-{i}", partial(verify, target, fix["files"], crash_input, *seconds_and_rest))
        else:
            check = stage(f"verify-{i}", lambda: {"verdict": REJECTED, "flags": ["the model changed nothing"], "checks": {}})
        proved = None
        if check["verdict"] == MACHINE_CHECKED and cfg.bound_model and finding.get("bits", 64) == 64:  # CBMC runs as 64-bit
            proved = stage(f"bound-{i}", partial(bound, target, fix["files"], finding, fix["diff"], cfg.bound_model))
            seconds += proved["seconds"]
        claim = proof["claims"][finding["claim"]] if finding["claim"] is not None else None
        (out / f"report-{i}.md").write_text(report(target, finding, claim, fix, check, proved), encoding="utf-8")
        seconds += fix["seconds"] + check["seconds"]
    return stage("done", lambda: {"target": target.name, "total_seconds": round(seconds, 1)})
