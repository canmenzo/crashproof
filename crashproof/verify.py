"""Stage 4, verify: four checks a patch must pass, and still it is only "machine-checked".

1. the original crash is gone
2. the benign tests print byte-identical output before and after
3. a fuzz pass seeded with the crash input finds no crash
4. mutated variants of the crash input do not crash

A program can hold two bugs. A patch for one is not blamed for the other. A crash that is still
found after the patch is left out when it belongs to another finding of the same pass:

- it has the same top three frames (the other bug was hidden behind the patched one). The type may differ:
  a wild index is an overflow, a bus error or a segv, depending on where it lands. Or
- it sits in that finding's function and the unpatched build crashes on the same input in the
  same way (the patch changed nothing about it).

Such crashes are counted and flagged, so the reviewer sees that the program still crashes.

Published AIxCC analysis found that 38 to 46 percent of patches that passed
automatic checks were still wrong in meaning. So the best label here is
"machine-checked, needs human review". Nothing is ever called fixed.
"""

from __future__ import annotations

import random
from typing import Any

from crashproof import mac
from crashproof.sanitizer import parse_report
from crashproof.scope import Target

CHECKS = ["builds", "crash_gone", "benign_identical", "fuzz_clean", "variants_clean"]
MACHINE_CHECKED = "machine-checked, needs human review"
REJECTED = "rejected"


def mutate(data: bytes, count: int = 200, seed: int = 1) -> list[bytes]:
    """Close relatives of an input: a few bytes flipped, inserted, repeated or cut. Same seed, same list."""
    rng = random.Random(seed)
    variants = []
    for _ in range(count):
        b = bytearray(data)
        for _ in range(rng.randint(1, 3)):
            pos = rng.randrange(len(b)) if b else 0
            kind = rng.choice(["flip", "set", "insert", "delete", "repeat", "truncate"])
            if kind == "insert" or not b:
                b[pos:pos] = bytes(rng.randrange(256) for _ in range(rng.randint(1, 8)))
            elif kind == "flip":
                b[pos] ^= 1 << rng.randrange(8)
            elif kind == "set":
                b[pos] = rng.choice([0, 1, 0x7F, 0x80, 0xFF])
            elif kind == "delete":
                del b[pos : pos + rng.randint(1, 4)]
            elif kind == "repeat":
                b[pos:pos] = b[pos : pos + rng.randint(1, 16)] * rng.randint(1, 4)
            else:
                del b[pos:]
        variants.append(bytes(b))
    return variants


def judge(checks: dict[str, bool]) -> tuple[str, list[str]]:
    """The verdict and any warning flags, from the five checks."""
    flags = []
    if not checks["builds"]:
        return REJECTED, ["the patched source does not build"]
    if checks["crash_gone"] and not checks["benign_identical"]:
        flags.append("symptom hiding suspected: the crash is gone but valid inputs now behave differently")
    if checks["crash_gone"] and not (checks["fuzz_clean"] and checks["variants_clean"]):
        flags.append("incomplete: this input no longer crashes but nearby inputs still do")
    return (MACHINE_CHECKED if all(checks[c] for c in CHECKS) else REJECTED), flags


def clean(run: dict[str, Any]) -> bool:
    crash = parse_report(run["stderr"], "patched/")
    return run["exit"] == 0 and not run["killed"] and (crash is None or crash.minor)


def sort_crashes(found: dict[str, Any], elsewhere: frozenset[str]) -> tuple[list[str], int]:
    """Crashes on the patched build: the signatures this patch has to answer for, and how many are another finding's.

    elsewhere holds the signatures of the other findings of the pass.
    """
    their_places = {signature.partition(" in ")[2] for signature in elsewhere}
    their_functions = {place.split(" < ")[0] for place in their_places}
    mine, others = [], 0
    for item in found["crashes"]:
        now, before = parse_report(item["stderr"], "patched/"), parse_report(item["baseline_stderr"], "orig/")
        if now is None or not now.frames:
            mine.append("a crash with no readable report")
        elif now.signature.partition(" in ")[2] in their_places:
            others += 1  # hidden behind the patched bug until now
        elif before and before.signature == now.signature and now.frames[0].function in their_functions:
            others += 1  # the patch changed nothing about it
        else:
            mine.append(now.signature)
    if found["saved"] and not found["crashes"]:
        mine.append("crashes that could not be read back")
    return sorted(set(mine)), others


def verify(
    target: Target,
    patched: dict[str, str],
    crash_input: bytes,
    fuzz_seconds: int,
    elsewhere: frozenset[str] = frozenset(),
    bits: int = 64,
) -> dict[str, Any]:
    """elsewhere: the signatures of the other findings of this pass, which this patch is not meant to fix.

    With bits 32 the crash input and its variants also run on 32-bit builds. The fuzz pass is 64-bit only.
    """
    files = {
        **mac.tree(target.src, "orig/"),
        **{"patched/" + name: text.encode() for name, text in patched.items()},
        **mac.tree(target.tests, "tests/"),
        "harness.c": target.harness.read_bytes(),
        "seeds/crash": crash_input,
    }
    variants = mutate(crash_input)
    files.update({f"variants/{i:03d}": v for i, v in enumerate(variants)})
    tests = sorted(name for name in files if name.startswith("tests/"))
    steps: list[dict[str, Any]] = [
        {"op": "build", "src": "orig", "out": "bin/cli_orig"},
        {"op": "build", "src": "patched", "out": "bin/cli_new"},
        {"op": "build", "src": "patched", "harness": "harness.c", "out": "bin/fuzz_new"},
        {"op": "build", "src": "orig", "harness": "harness.c", "out": "bin/fuzz_orig"},
        {"op": "run", "bin": "bin/fuzz_new", "inputs": ["seeds/crash"]},
        {"op": "run", "bin": "bin/cli_orig", "inputs": tests, "fuzzer": False},
        {"op": "run", "bin": "bin/cli_new", "inputs": tests, "fuzzer": False},
        {"op": "fuzz", "bin": "bin/fuzz_new", "baseline": "bin/fuzz_orig", "seeds": "seeds", "seconds": fuzz_seconds},
        {
            "op": "sweep",
            "bin": "bin/fuzz_new",
            "baseline": "bin/fuzz_orig",
            "inputs": sorted(n for n in files if n.startswith("variants/")),
        },
    ]
    if bits == 32:
        files.update(mac.ASAN32)
        builds, (run, sweep) = steps[2:4], (steps[4], steps[8])
        as_32 = {"bin": "bin/new32", "baseline": "bin/orig32", "bits": 32}
        steps += [{**step, "out": out, "bits": 32} for step, out in zip(builds, ("bin/new32", "bin/orig32"), strict=True)]
        steps += [{**run, **as_32}, {**sweep, **as_32}]
    results = mac.run_job(files, steps, wall=fuzz_seconds + 900)
    orig_cli, new_cli, new_fuzz, _, crash, before, after, fuzz, swept = results[:9]
    if bits == 32:
        new32, _, crash32, swept32 = results[9:]
        new_fuzz["ok"] = new_fuzz["ok"] and new32["ok"]
        crash["runs"] += crash32["runs"]
        swept["crashes"] += swept32["crashes"]
        swept["saved"] += swept32["saved"]
        swept["killed"] = swept["killed"] or swept32["killed"]
    left, others = sort_crashes(fuzz, elsewhere)
    left_variants, other_variants = sort_crashes(swept, elsewhere)

    def outputs(result: dict[str, Any]) -> list[tuple[str, int, str]]:
        return [(r["input"], r["exit"], r["stdout_b64"]) for r in result["runs"]]

    changed = [a[0] for a, b in zip(outputs(before), outputs(after), strict=True) if a != b]
    built = orig_cli["ok"] and new_cli["ok"] and new_fuzz["ok"]
    checks = {
        "builds": built,
        "crash_gone": bool(crash["runs"]) and all(clean(run) for run in crash["runs"]),
        "benign_identical": bool(tests) and not changed,
        "fuzz_clean": not left and not fuzz["killed"],
        "variants_clean": built and not left_variants and not swept["killed"],
    }
    verdict, flags = judge(checks)
    if others or other_variants:
        inspected = f"{others} of {len(fuzz['crashes'])} inspected"
        seen = f"{fuzz['saved']} crashes in the fuzz pass ({inspected}) and {other_variants} variants"
        flags.append(f"not fixed by this patch: {seen} belong to other findings: {'; '.join(sorted(elsewhere))}")
    return {
        "verdict": verdict,
        "flags": flags,
        "checks": checks,
        "benign_tests": len(tests),
        "benign_changed": changed,
        "variants": len(variants),
        "fuzz_seconds": fuzz_seconds,
        "crashes_left": sorted(set(left + left_variants)),
        "build_log": "" if checks["builds"] else new_cli["log"] or new_fuzz["log"] or orig_cli["log"],
    }
