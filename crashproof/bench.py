"""The bench: run training targets and compare the result with the answer key in bench/truth.json.

Level 1 is twelve one-file programs of about 150 lines. Level 2 is twelve programs of 600 to 800 lines
over several files, with code that looks wrong and is safe. In both levels half of the targets have
planted bugs and the other half are their clean twins.

The headline number is at function level: a planted bug counts as proven when a claim names it and that
claim's own input makes the sanitizer stop in the named function. The answer key is used only here,
after the fact, to split what was not proven into wrong claims and real bugs whose input did not work.
"""

from __future__ import annotations

import json
import re
import shutil
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from crashproof.bound import NOT_DECIDED, PROVED, REFUTED
from crashproof.ledger import RESULTS, ROOT
from crashproof.mac import MacUnavailable
from crashproof.model import ModelUnavailable
from crashproof.pipeline import Config, run_pass
from crashproof.scope import load_target
from crashproof.verify import MACHINE_CHECKED

PROOF_OUTCOMES = (PROVED, REFUTED, NOT_DECIDED)

TRUTH = ROOT / "bench" / "truth.json"
CONFIDENCE_BANDS = [(0.0, 0.5), (0.5, 0.8), (0.8, 0.95), (0.95, 1.0)]


def attempt(name: str, out: Path, cfg: Config) -> str:
    """One pass, tried up to three times if the model or the Mac is not available. Returns the error, if any."""
    for tries in range(3):
        try:
            run_pass(load_target(name), out, cfg)
            return ""
        except (ModelUnavailable, MacUnavailable) as err:
            error = f"{type(err).__name__}: {err}"
            time.sleep(30 * (tries + 1))
    return error


def read_pass(out: Path) -> dict[str, Any]:
    def load(name: str) -> dict[str, Any]:
        path = out / name
        data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        return data

    proof = load("proof.json")
    findings = proof.get("findings", [])
    for i, finding in enumerate(findings):
        finding["patched"] = bool(load(f"patch-{i}.json").get("diff"))
        finding["verdict"] = load(f"verify-{i}.json").get("verdict", "")
        finding["bounded_proof"] = load(f"bound-{i}.json").get("outcome", "")
    return {
        "claims": proof.get("claims", load("claims.json").get("claims", [])),
        "findings": findings,
        "fuzz_signatures": proof.get("fuzz_signatures", []),
        "seconds": load("done.json").get("total_seconds", 0),
    }


def crash_functions(signature: str) -> set[str]:
    """'heap-buffer-overflow in a < b < c' gives {a, b, c}."""
    return set(signature.partition(" in ")[2].split(" < "))


def judge_claim(key: dict[str, Any], claim: dict[str, Any]) -> dict[str, Any]:
    """Compare one claim with the answer key: which planted bug it names, and which one its input reached."""
    named = set(re.findall(r"\w+", claim["function"]))
    crashed_in = crash_functions(claim.get("signature", ""))
    names = [i for i, bug in enumerate(key["bugs"]) if named & set(bug["cause"] + bug["crash"])]
    hits = [i for i, bug in enumerate(key["bugs"]) if crashed_in & set(bug["crash"])]
    return {
        "function": claim["function"],
        "bug_class": claim.get("bug_class", ""),
        "confidence": float(claim.get("confidence", 0)),
        "match": claim.get("match", ""),
        "proven": bool(claim.get("proven")),
        "names_bug": names[0] if names else None,
        "input_hits_bug": hits[0] if hits else None,
        "on_decoy": bool(named & set(key["decoys"])),
    }


def score_target(name: str, key: dict[str, Any], data: dict[str, Any]) -> dict[str, Any]:
    """Compare one pass with the answer key, bug by bug and claim by claim."""
    claims = [judge_claim(key, claim) for claim in data["claims"]]
    fuzzed: set[str] = set().union(*(crash_functions(s) for s in data["fuzz_signatures"]))

    def on(bug: dict[str, Any], finding: dict[str, Any]) -> bool:
        return bool(set(bug["crash"]) & {frame["function"] for frame in finding["frames"][:3]})

    bugs = []
    for i, bug in enumerate(key["bugs"]):
        findings = [f for f in data["findings"] if on(bug, f)]
        bugs.append(
            {
                "class": bug["class"],
                "claimed": any(c["names_bug"] == i for c in claims),
                "proven": any(c["names_bug"] == i and c["proven"] and c["input_hits_bug"] == i for c in claims),
                "input_hit": any(c["input_hits_bug"] == i for c in claims),
                "fuzz_found": bool(fuzzed & set(bug["crash"])),
                "patched": any(f["patched"] for f in findings),
                "checked": any(f["verdict"] == MACHINE_CHECKED for f in findings),
                "bounded_proof": next((f["bounded_proof"] for f in findings if f["bounded_proof"]), ""),
            }
        )
    return {
        "target": name,
        "level": key["level"],
        "program": key["program"],
        "bugs": bugs,
        "claims": claims,
        "unplanned": [f["signature"] for f in data["findings"] if not any(on(bug, f) for bug in key["bugs"])],
        "seconds": data["seconds"],
        "error": data.get("error", ""),
    }


def calibration(claims: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Claimed confidence against what happened, in four bands."""
    rows = []
    for low, high in CONFIDENCE_BANDS:
        band = [c for c in claims if low <= c["confidence"] < high or (high == 1.0 and c["confidence"] >= 1.0)]
        rows.append(
            {
                "band": f"{low:.2f} to {high:.2f}",
                "claims": len(band),
                "proven": sum(c["proven"] for c in band),
                "real_by_answer_key": sum(c["names_bug"] is not None for c in band),
            }
        )
    return rows


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    bugs = [bug for row in rows for bug in row["bugs"]]
    claims = [claim for row in rows for claim in row["claims"]]
    wrong = [c for c in claims if c["names_bug"] is None]
    seconds = [row["seconds"] for row in rows if row["seconds"]]
    return {
        "targets": len(rows),
        "planted_bugs": len(bugs),
        "bugs_claimed": sum(b["claimed"] for b in bugs),
        "bugs_proven": sum(b["proven"] for b in bugs),
        "bugs_reached_by_a_claim_input": sum(b["input_hit"] for b in bugs),
        "bugs_found_by_fuzz": sum(b["fuzz_found"] for b in bugs),
        "bugs_found_by_fuzz_only": sum(b["fuzz_found"] and not b["input_hit"] for b in bugs),
        "bugs_patched": sum(b["patched"] for b in bugs),
        "bugs_machine_checked": sum(b["checked"] for b in bugs),
        "bounded_proofs": {outcome: sum(b["bounded_proof"] == outcome for b in bugs) for outcome in PROOF_OUTCOMES},
        "claims": len(claims),
        "claims_proven": sum(c["proven"] for c in claims),
        "claims_file_level_only": sum(c["match"] == "file" for c in claims),
        "claims_crash_elsewhere": sum(c["match"] == "elsewhere" for c in claims),
        "wrong_claims_before_gate": len(wrong),
        "wrong_claims_after_gate": sum(c["proven"] for c in wrong),
        "not_proven_real_bug": sum(not c["proven"] for c in claims if c["names_bug"] is not None),
        "not_proven_wrong_claim": sum(not c["proven"] for c in wrong),
        "claims_on_decoys": sum(c["on_decoy"] for c in claims),
        "calibration": calibration(claims),
        "unplanned_crashes": {row["target"]: row["unplanned"] for row in rows if row["unplanned"]},
        "seconds_per_target": round(sum(seconds) / len(seconds), 1) if seconds else 0,
        "errors": {row["target"]: row["error"] for row in rows if row["error"]},
    }


def table(rows: list[dict[str, Any]], s: dict[str, Any]) -> str:
    def count(row: dict[str, Any], field: str) -> str:
        return f"{sum(bug[field] for bug in row['bugs'])} of {len(row['bugs'])}" if row["bugs"] else ""

    lines = [
        "| target | program | planted | claims | bugs claimed | proven | reached by fuzz | patched | checked "
        "| wrong claims | wrong and proven | seconds |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for row in rows:
        wrong = [c for c in row["claims"] if c["names_bug"] is None]
        cells = [row["target"], row["program"], ", ".join(bug["class"] for bug in row["bugs"]) or "none (clean twin)"]
        cells += [str(len(row["claims"]))] + [count(row, f) for f in ("claimed", "proven", "fuzz_found", "patched", "checked")]
        cells += [str(len(wrong)), str(sum(c["proven"] for c in wrong)), str(row["seconds"])]
        lines.append("| " + " | ".join(cells) + " |")
    lines += [
        "",
        f"- planted bugs: {s['planted_bugs']}, named by a claim {s['bugs_claimed']}, proven at function level"
        f" {s['bugs_proven']}, reached by any claim's input {s['bugs_reached_by_a_claim_input']}",
        f"- found by the fuzz pass: {s['bugs_found_by_fuzz']} ({s['bugs_found_by_fuzz_only']} by fuzzing only)",
        f"- patched {s['bugs_patched']}, machine-checked {s['bugs_machine_checked']}",
        "- bounded proof with CBMC: " + ", ".join(f"{outcome} {count}" for outcome, count in s["bounded_proofs"].items()),
        f"- claims: {s['claims']}, proven at function level {s['claims_proven']}, crash only in the claimed file"
        f" {s['claims_file_level_only']}, crash elsewhere {s['claims_crash_elsewhere']}",
        f"- wrong claims by the answer key: {s['wrong_claims_before_gate']} before the gate,"
        f" {s['wrong_claims_after_gate']} after it",
        f"- not proven: {s['not_proven_real_bug']} name a real planted bug (the input did not work),"
        f" {s['not_proven_wrong_claim']} are wrong",
        f"- claims that name a function with planted safe-but-odd code: {s['claims_on_decoys']}",
        f"- seconds per target: {s['seconds_per_target']} (includes waiting for the Mac, which runs one job at a time)",
        "",
        "| claimed confidence | claims | proven | real by the answer key |",
        "|---|---|---|---|",
    ]
    lines += [f"| {c['band']} | {c['claims']} | {c['proven']} | {c['real_by_answer_key']} |" for c in s["calibration"]]
    if s["unplanned_crashes"]:
        lines.append(f"\n- crashes that were not planted, look at these: {json.dumps(s['unplanned_crashes'])}")
    if s["errors"]:
        lines.append(f"\n- targets that did not finish: {json.dumps(s['errors'])}")
    return "\n".join(lines) + "\n"


def bench(cfg: Config, level: int, run: str, parallel: int, fresh: bool) -> str:
    """Run every target of one level. Results go to results/bench-<name>/ and results/bench-<name>.json and .md."""
    truth: dict[str, Any] = json.loads(TRUTH.read_text(encoding="utf-8"))
    names = [name for name, key in truth.items() if key["level"] == level]
    label = f"L{level}-{cfg.scan_model}-run{run}"
    root = RESULTS / f"bench-{label}"
    if fresh:
        shutil.rmtree(root, ignore_errors=True)
    start = time.monotonic()
    with ThreadPoolExecutor(max_workers=parallel) as pool:
        errors = list(pool.map(lambda name: attempt(name, root / name, cfg), names))
    rows = []
    for name, error in zip(names, errors, strict=True):
        rows.append(score_target(name, truth[name], {**read_pass(root / name), "error": error}))
    summary = summarize(rows)
    result = {
        "label": label,
        "level": level,
        "scan_model": cfg.scan_model,
        "patch_model": cfg.patch_model if cfg.max_patches else "",
        "day": time.strftime("%Y-%m-%d"),
        "wall_seconds": round(time.monotonic() - start, 1),
    }
    (RESULTS / f"bench-{label}.json").write_text(json.dumps({**result, "summary": summary, "targets": rows}, indent=1), "utf-8")
    text = table(rows, summary)
    (RESULTS / f"bench-{label}.md").write_text(text, encoding="utf-8")
    return text


def compare(labels: list[str]) -> str:
    """One table over several finished bench runs, and the calibration per model over all of its runs."""
    runs = [json.loads((RESULTS / f"bench-{label}.json").read_text(encoding="utf-8")) for label in labels]
    fields = [
        ("planted bugs", "planted_bugs"),
        ("named by a claim", "bugs_claimed"),
        ("proven, function level (recall)", "bugs_proven"),
        ("reached by any claim's input", "bugs_reached_by_a_claim_input"),
        ("found by the 20 second fuzz pass", "bugs_found_by_fuzz"),
        ("found by fuzzing only", "bugs_found_by_fuzz_only"),
        ("claims", "claims"),
        ("claims proven, function level", "claims_proven"),
        ("crash only in the claimed file", "claims_file_level_only"),
        ("crash elsewhere", "claims_crash_elsewhere"),
        ("wrong claims before the gate", "wrong_claims_before_gate"),
        ("wrong claims after the gate", "wrong_claims_after_gate"),
        ("not proven, but names a real planted bug", "not_proven_real_bug"),
        ("not proven and wrong", "not_proven_wrong_claim"),
        ("claims on planted safe-but-odd code", "claims_on_decoys"),
    ]
    lines = ["| | " + " | ".join(run["label"] for run in runs) + " |", "|---" * (len(runs) + 1) + "|"]
    lines += [f"| {text} | " + " | ".join(str(run["summary"][key]) for run in runs) + " |" for text, key in fields]
    for model in dict.fromkeys(run["scan_model"] for run in runs):
        claims = [c for run in runs if run["scan_model"] == model for row in run["targets"] for c in row["claims"]]
        lines += ["", f"Calibration, {model}, all runs together:", ""]
        lines += ["| claimed confidence | claims | proven | share proven | real by the answer key |", "|---|---|---|---|---|"]
        for band in calibration(claims):
            share = f"{band['proven'] / band['claims']:.0%}" if band["claims"] else "-"
            lines.append(f"| {band['band']} | {band['claims']} | {band['proven']} | {share} | {band['real_by_answer_key']} |")
    return "\n".join(lines) + "\n"
