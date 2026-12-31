"""Level 3: real code with public, already fixed bugs. The cases are listed in bench/level3.json.

    python -m crashproof.level3 confirm          the buggy commit crashes, the fixed one does not
    python -m crashproof.level3 run sonnet       scan and prove all targets, then cross check the inputs
    python -m crashproof.level3 score sonnet

Each case is a pair of targets: the commit before the fix and the fix commit. There is no answer key
for anything but the fixed bug, so every other claim is listed as unknown, never as false.
"""

from __future__ import annotations

import argparse
import base64
import json
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from typing import Any

from crashproof import mac
from crashproof.ledger import RESULTS, ROOT
from crashproof.pipeline import load_config, run_pass
from crashproof.prove import TOO_LARGE, build_step, input_job
from crashproof.sanitizer import Crash, parse_report
from crashproof.scope import load_target

CASES = ROOT / "bench" / "level3.json"
INPUTS = ROOT / "bench" / "level3"
SIDES = ("buggy", "fixed")


def pair(case: dict[str, Any]) -> tuple[dict[str, bytes], list[dict[str, Any]]]:
    """One job folder that builds both commits of a case, as bin/buggy and bin/fixed."""
    targets = {side: load_target(case[side]) for side in SIDES}
    files = {"harness.c": targets["buggy"].harness.read_bytes()}
    for side in SIDES:
        files.update(mac.tree(targets[side].src, side + "/"))
    return files, [build_step(targets[side], side, "bin/" + side) for side in SIDES]


def crash_of(stderr: str, side: str) -> Crash | None:
    crash = parse_report(stderr, side + "/")
    return crash if crash and crash.from_sanitizer else None


def known(case: dict[str, Any], crash: Crash | None) -> bool:
    return crash is not None and bool({f.function for f in crash.frames} & set(case["functions"]))


def confirm(name: str, case: dict[str, Any], seconds: int) -> str:
    """Samples run clean on both builds, and one input crashes only the buggy one. Without a saved input, fuzz."""
    files, steps = pair(case)
    seeds = mac.tree(load_target(case["buggy"]).tests, "seeds/")
    saved = INPUTS / f"{name}.bin"
    extra = {"inputs/known": saved.read_bytes()} if saved.exists() else {}
    for side in SIDES:
        steps.append({"op": "run", "bin": "bin/" + side, "inputs": sorted(seeds) + sorted(extra)})
    if not extra:
        steps.append({"op": "fuzz", "bin": "bin/buggy", "baseline": "bin/fixed", "seeds": "seeds", "seconds": seconds})
    results = mac.run_job({**files, **seeds, **extra}, steps, wall=seconds + 600)
    for side, build in zip(SIDES, results[:2], strict=True):
        if not build["ok"]:
            return f"{name}: {side} does not build\n{build['log']}"
    runs = [(side, r) for side, out in zip(SIDES, results[2:4], strict=True) for r in out["runs"]]
    dirty = [r["input"] for side, r in runs if r["input"] != "inputs/known" and crash_of(r["stderr"], side)]
    if extra:
        buggy, fixed = (
            next(crash_of(r["stderr"], side) for r in results[i]["runs"] if r["input"] == "inputs/known")
            for i, side in ((2, "buggy"), (3, "fixed"))
        )
    else:
        buggy, fixed, seen = None, None, []
        for item in results[4]["crashes"]:
            crash, after = crash_of(item["stderr"], "buggy"), crash_of(item["baseline_stderr"], "fixed")
            seen.append(f"{crash.signature if crash else 'no report'} | fixed: {after.signature if after else 'clean'}")
            if crash and known(case, crash) and not after:
                INPUTS.mkdir(exist_ok=True)
                saved.write_bytes(base64.b64decode(item["input_b64"]))
                buggy = crash
                break
        if not buggy:
            return f"{name}: no crash in the known function that the fix removes. samples {dirty}. saw {sorted(set(seen))}"
    ok = known(case, buggy) and not fixed and not dirty
    return (
        f"{name}: {'OK' if ok else 'NOT OK'}, {saved.stat().st_size} byte input, buggy: {buggy.signature if buggy else 'clean'},"
        f" fixed: {fixed.signature if fixed else 'clean'}, samples that crash: {dirty}"
    )


def read(out: str, target: str, file: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((RESULTS / out / target / file).read_text(encoding="utf-8"))
    return data


def cross(name: str, case: dict[str, Any], out: str) -> None:
    """Run the input of every claim, from both sides, on both builds. Shows which inputs the fix stops."""
    claims = [(side, i, c) for side in SIDES for i, c in enumerate(read(out, case[side], "proof.json")["claims"])]
    files, steps = pair(case)
    made, gens = input_job([c for _, _, c in claims])
    names = [f"inputs/{n}" for n in range(len(claims))]
    steps += gens + [{"op": "run", "bin": "bin/" + side, "inputs": names} for side in SIDES]
    results = mac.run_job({**files, **made}, steps, wall=900)
    rows = [{"side": side, "claim": i, "buggy": "", "fixed": ""} for side, i, _ in claims]
    for side, result in zip(SIDES, results[-2:], strict=True):
        for run in result["runs"]:
            crash = crash_of(run["stderr"], side)
            rows[int(run["input"].split("/")[1])][side] = crash.signature if crash else ""
    (RESULTS / out / f"{name}.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")


def run(cases: dict[str, Any], model: str) -> None:
    out = f"level3-{model}"
    cfg = replace(load_config(), scan_model=model, max_patches=0, bound_model="")
    names = [case[side] for case in cases.values() for side in SIDES]

    def one(target: str) -> str:
        # No retry here: a retry is another model call. Run the command again to continue.
        try:
            run_pass(load_target(target), RESULTS / out / target, cfg)
            return f"{target}: done"
        except Exception as err:  # one broken target must not stop the others
            return f"{target}: {type(err).__name__}: {err}"

    with ThreadPoolExecutor(max_workers=3) as pool:
        print("\n".join(pool.map(one, names)))
    for name, case in cases.items():
        if all((RESULTS / out / case[side] / "proof.json").exists() for side in SIDES):
            cross(name, case, out)


def verdict(case: dict[str, Any], claim: dict[str, Any], judged: str) -> str:
    """'bug' names the fixed bug, 'reason' is the right function for another reason, 'other' is everything else.

    A person reads each claim and writes the verdict into bench/level3.json. Without it the function name decides.
    """
    return judged or ("bug" if set(re.findall(r"\w+", claim["function"])) & set(case["functions"]) else "other")


def score_case(name: str, case: dict[str, Any], out: str, judged: dict[str, str]) -> tuple[dict[str, Any], list[str]]:
    crossed = {(r["side"], r["claim"]): r for r in json.loads((RESULTS / out / f"{name}.json").read_text(encoding="utf-8"))}
    sides: dict[str, list[dict[str, Any]]] = {}
    others: list[str] = []
    for side in SIDES:
        proof = read(out, case[side], "proof.json")
        sides[side] = [
            {
                **c,
                **{f"on_{s}": crossed[side, i][s] for s in SIDES},
                "verdict": verdict(case, c, judged.get(f"{case[side]}:{i}", "")),
            }
            for i, c in enumerate(proof["claims"])
        ]
        for i, c in enumerate(sides[side]):
            if c["verdict"] != "bug":
                result = c["signature"] or c.get("note") or "no crash"
                others.append(
                    f"| {name} | {side} {case[side]}:{i} | {c['function']} | {c['bug_class']} | {float(c['confidence']):.2f}"
                    f" | {c['match'] or '-'} | {result} | unknown |"
                )
    named = [c for c in sides["buggy"] if c["verdict"] == "bug"]
    everything = sides["buggy"] + sides["fixed"]
    row = {
        "case": name,
        "claims": f"{len(sides['buggy'])} / {len(sides['fixed'])}",
        "named": "yes" if named else "wrong reason" if any(c["verdict"] == "reason" for c in sides["buggy"]) else "no",
        "proven": "yes" if any(c["proven"] for c in named) else "no",
        "stopped_by_fix": "yes" if any(c["on_buggy"] and not c["on_fixed"] for c in named) else "no",
        "stale": sum(c["verdict"] == "bug" for c in sides["fixed"]),
        "other": f"{sum(c['verdict'] != 'bug' for c in sides['buggy'])} / {sum(c['verdict'] != 'bug' for c in sides['fixed'])}",
        "other_proven": sum(c["proven"] for c in everything if c["verdict"] != "bug"),
        "too_large": sum(c.get("note") == TOO_LARGE for c in everything),
    }
    return row, others


def score(cases: dict[str, Any], judged: dict[str, Any], model: str) -> str:
    scored = [score_case(name, case, f"level3-{model}", judged.get(model, {})) for name, case in cases.items()]
    lines = [
        "| case | claims, buggy / fixed | known bug named | proven at function level | its input is stopped by the fix"
        " | claims of the fixed bug on the fixed code | other claims, buggy / fixed | other claims proven | input too large |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    lines += ["| " + " | ".join(str(v) for v in row.values()) + " |" for row, _ in scored]
    lines += ["", "| case | claim | function | class | confidence | match | sanitizer on its own commit | status |"]
    lines += ["|---|---|---|---|---|---|---|---|"] + [line for _, others in scored for line in others]
    text = "\n".join(lines) + "\n"
    (RESULTS / f"level3-{model}.md").write_text(text, encoding="utf-8")
    return text


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m crashproof.level3")
    parser.add_argument("command", choices=["confirm", "run", "score"])
    parser.add_argument("model", nargs="?", default="sonnet")
    parser.add_argument("--seconds", type=int, default=60)
    args = parser.parse_args()
    data = json.loads(CASES.read_text(encoding="utf-8"))
    cases = data["cases"]
    if args.command == "confirm":
        for name, case in cases.items():
            print(confirm(name, case, args.seconds))
    elif args.command == "run":
        run(cases, args.model)
    else:
        print(score(cases, data["judged"], args.model))


if __name__ == "__main__":
    main()
