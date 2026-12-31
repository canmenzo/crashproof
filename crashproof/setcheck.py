"""Checks the training set against its answer key. No model is involved.

    uv run crashproof check-set

For every target the saved crash files (bench/crashes, found by the fuzzer when the set was made) are
replayed, and a fuzz pass seeded with the benign tests runs. A target with planted bugs passes when the
fuzzer reaches each of them and nothing unplanned crashes. A clean target passes when its twin's crash
files and a longer fuzz pass, seeded with those files too, produce nothing.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from crashproof import mac
from crashproof.ledger import RESULTS, ROOT
from crashproof.sanitizer import parse_report
from crashproof.scope import load_target

TRUTH = ROOT / "bench" / "truth.json"
CRASHES = ROOT / "bench" / "crashes"


def top_functions(report: str) -> list[str]:
    crash = parse_report(report)
    return [f.function for f in crash.frames[:3]] if crash and crash.from_sanitizer else []


def check_target(name: str, key: dict[str, Any], seconds: int) -> dict[str, Any]:
    target = load_target(name)
    saved = CRASHES / (name if key["bugs"] else key["twin"])
    crashes = {f"crashes/{p.name}": p.read_bytes() for p in sorted(saved.glob("*"))}
    seeds = mac.tree(target.tests, "seeds/")
    if not key["bugs"]:
        seeds.update({"seeds/" + Path(path).name: data for path, data in crashes.items()})
    files = {**mac.tree(target.src, "src/"), "harness.c": target.harness.read_bytes(), **crashes, **seeds}
    steps: list[dict[str, Any]] = [
        {"op": "build", "src": "src", "harness": "harness.c", "out": "bin/fuzz"},
        {"op": "run", "bin": "bin/fuzz", "inputs": sorted(crashes)},
        {"op": "fuzz", "bin": "bin/fuzz", "seeds": "seeds", "seconds": seconds},
    ]
    build, replay, fuzz = mac.run_job(files, steps, wall=seconds + 600)
    replayed = [top_functions(run["stderr"]) for run in replay["runs"]]
    fuzzed = [top_functions(crash["stderr"]) for crash in fuzz["crashes"]]
    planted = {function for bug in key["bugs"] for function in bug["crash"]}
    reached = [any(set(bug["crash"]) & set(stack) for stack in fuzzed) for bug in key["bugs"]]
    replays = [bool(set(bug["crash"]) & set(stack)) for bug, stack in zip(key["bugs"], replayed, strict=False)]
    unplanned = sorted({" < ".join(stack) for stack in replayed + fuzzed if stack and not planted & set(stack)})
    if key["bugs"]:
        ok = build["ok"] and all(reached) and all(replays) and not unplanned
    else:
        ok = build["ok"] and fuzz["saved"] == 0 and not fuzz["killed"] and not any(replayed)
    return {
        "target": name,
        "level": key["level"],
        "bugs": len(key["bugs"]),
        "crash_files": len(crashes),
        "crash_files_hit_their_bug": sum(replays),
        "bugs_reached_by_fuzz": sum(reached),
        "fuzz_seconds": seconds,
        "fuzz_saved": fuzz["saved"],
        "unplanned": unplanned,
        "ok": ok,
    }


def check_set(level: int | None, buggy_seconds: int, clean_seconds: int) -> str:
    truth: dict[str, Any] = json.loads(TRUTH.read_text(encoding="utf-8"))
    names = [name for name, key in truth.items() if level in (None, key["level"])]
    rows = [check_target(name, truth[name], buggy_seconds if truth[name]["bugs"] else clean_seconds) for name in names]
    lines = [
        "| target | level | planted bugs | crash files that hit their bug | bugs the fuzzer reached | fuzz seconds "
        "| crashes saved | unplanned | verdict |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        cells = [r["target"], r["level"], r["bugs"], f"{r['crash_files_hit_their_bug']} of {r['crash_files']}"]
        cells += [f"{r['bugs_reached_by_fuzz']} of {r['bugs']}", r["fuzz_seconds"], r["fuzz_saved"]]
        cells += [", ".join(r["unplanned"]) or "-", "ok" if r["ok"] else "FAILED"]
        lines.append("| " + " | ".join(str(c) for c in cells) + " |")
    text = "\n".join(lines) + "\n"
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "set-check.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")
    (RESULTS / "set-check.md").write_text(text, encoding="utf-8")
    return text
