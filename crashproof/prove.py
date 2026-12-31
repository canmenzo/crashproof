"""Stage 2, prove: a claim counts only if its input makes a sanitizer report in the claimed function.

One job on the Mac: build with ASan and UBSan, run every claimed input, then a
short fuzz pass seeded with those inputs. The inputs also run on a 32-bit build,
which counts where the 64-bit build did not prove the claim. What only the fuzzer found is kept
apart from what the model proved. A crash that lands somewhere other than the
claimed function is a real finding, but it does not prove the claim: the match
level (function, file, elsewhere) is recorded for every claim.
"""

from __future__ import annotations

import base64
import re
from dataclasses import asdict
from typing import Any

from crashproof import mac
from crashproof.sanitizer import Crash, match_claim, parse_report
from crashproof.scope import Target


def finding(
    crash: Crash, found_by: str, data: bytes, report: str, claim: int | None = None, match: str = "", bits: int = 64
) -> dict[str, Any]:
    return {
        "signature": crash.signature,
        "bug_type": crash.bug_type,
        "frames": [asdict(f) for f in crash.frames],
        "found_by": found_by,
        "bits": bits,
        "claim": claim,
        "match": match,
        "input_hex": data.hex(),
        "report": report,
    }


TOO_LARGE = "input too large for the sandbox"


def build_step(target: Target, src: str, out: str) -> dict[str, Any]:
    """The build of one target from the job folder src/, following its recipe."""
    recipe = {"sources": list(target.sources), "include": list(target.include), "defines": list(target.defines)}
    return {"op": "build", "src": src, "harness": "harness.c", "out": out, **recipe}


def input_job(claims: list[dict[str, Any]]) -> tuple[dict[str, bytes], list[dict[str, Any]]]:
    """Files and steps that turn each claim's test input into the file inputs/<claim number>."""
    files: dict[str, bytes] = {}
    steps: list[dict[str, Any]] = []
    for i, claim in enumerate(claims):
        if claim.get("input_script"):
            files[f"gen/{i}.py"] = claim["input_script"].encode()
            steps.append({"op": "gen", "script": f"gen/{i}.py", "out": f"inputs/{i}"})
        else:
            digits = re.sub(r"[^0-9a-fA-F]", "", claim.get("input_hex", ""))
            if digits and len(digits) % 2 == 0:
                files[f"inputs/{i}"] = bytes.fromhex(digits)
    return files, steps


def prove(target: Target, claims: list[dict[str, Any]], fuzz_seconds: int) -> dict[str, Any]:
    made, gens = input_job(claims)
    files = {**mac.tree(target.src, "src/"), "harness.c": target.harness.read_bytes(), **mac.ASAN32, **made}
    steps = [build_step(target, "src", "bin/fuzz"), {**build_step(target, "src", "bin/fuzz32"), "bits": 32}, *gens]
    names = [f"inputs/{i}" for i in range(len(claims))]
    steps.append({"op": "run", "bin": "bin/fuzz", "inputs": names})
    steps.append({"op": "run", "bin": "bin/fuzz32", "bits": 32, "inputs": names})
    steps.append({"op": "fuzz", "bin": "bin/fuzz", "seeds": "inputs", "seconds": fuzz_seconds})
    results = mac.run_job(files, steps, wall=fuzz_seconds + 600)

    build, build32 = results[:2]
    runs, runs32, fuzz = results[-3:]
    checked = [{**c, "crashed": False, "signature": "", "match": "", "proven": False} for c in claims]
    proven: list[dict[str, Any]] = []
    stray: list[dict[str, Any]] = []
    for bits, run in [(64, run) for run in runs["runs"]] + [(32, run) for run in runs32["runs"]]:
        i = int(run["input"].split("/")[1])
        crash = parse_report(run["stderr"])
        if not crash or not crash.from_sanitizer:
            continue
        match = match_claim(crash, claims[i]["function"], claims[i]["file"])
        if checked[i]["crashed"] and match != "function" or checked[i]["proven"]:
            continue  # the 32-bit run adds nothing to what the 64-bit run showed
        checked[i].update(crashed=True, signature=crash.signature, match=match, proven=match == "function", bits=bits)
        data = base64.b64decode(run["input_b64"])
        found_by = "claim" if match == "function" else "claim-input"
        (proven if match == "function" else stray).append(finding(crash, found_by, data, run["stderr"], i, match, bits))
    too_large = {step["out"] for step, result in zip(steps, results, strict=True) if result.get("too_large")}
    for i, claim in enumerate(checked):
        if f"inputs/{i}" in runs["missing"]:
            claim["note"] = TOO_LARGE if f"inputs/{i}" in too_large else "no usable input"

    found = []
    for item in fuzz["crashes"]:
        crash = parse_report(item["stderr"])
        if crash and crash.from_sanitizer:
            found.append(finding(crash, "fuzz", base64.b64decode(item["input_b64"]), item["stderr"]))

    unique: dict[str, dict[str, Any]] = {}
    for f in proven + stray + found:
        unique.setdefault(f["signature"], f)
    return {
        "build_ok": build["ok"],
        "build_log": "" if build["ok"] else build["log"],
        "build32_log": "" if build32["ok"] else build32["log"],
        "claims": checked,
        "findings": list(unique.values()),
        "fuzz_signatures": sorted({f["signature"] for f in found}),
        "fuzz_crashes_saved": fuzz["saved"],
    }
