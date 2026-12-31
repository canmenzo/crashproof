"""Stage 6, report: a Markdown draft for a person. Nothing here, or anywhere else, sends it."""

from __future__ import annotations

from typing import Any

from crashproof.scope import Target

FENCE = "```"


MATCH = {
    "function": "the crash is in the function the model named",
    "file": "the crash is in the file the model named, in another function",
    "elsewhere": "the crash is not where the model said, its input found something else",
}


def bounded_proof(proved: dict[str, Any]) -> list[str]:
    """The CBMC section of the draft: outcome, what was assumed, the harness, and a counterexample if there is one."""
    size = f" up to {proved['bytes']} bytes of input" if proved["outcome"] == "proved" else ""
    lines = [
        "",
        "## Bounded proof (CBMC)",
        f"Outcome: {proved['outcome']}{size}",
        "",
        f"- why: {proved['reason']}",
        f"- the same harness on the original source: {proved['original'] or 'not run'}",
        f"- what the harness covers, in the model's words: {proved.get('covers', '')}",
        f"- loop bound: {proved['unwind']}, harness attempts: {proved.get('attempts', 1)}",
    ]
    lines += [f"- an earlier harness was thrown away: {why}" for why in proved.get("earlier_attempts", [])]
    lines += ["- assumptions the proof rests on:"]
    lines += [f"  - `{a}`" for a in proved["assumptions"]] or ["  - none"]
    if proved["counterexample"]:
        lines += ["", "CBMC's counterexample, shortened:", "", FENCE, proved["counterexample"], FENCE]
    lines += ["", FENCE + "c", proved["harness"].strip(), FENCE]
    lines += ["", "A bounded proof says nothing about longer inputs or about what the code is meant to do."]
    return lines


def report(
    target: Target,
    finding: dict[str, Any],
    claim: dict[str, Any] | None,
    fix: dict[str, Any],
    check: dict[str, Any],
    proved: dict[str, Any] | None = None,
) -> str:
    where = finding["frames"][0] if finding["frames"] else {"function": "?", "file": "?", "line": 0}
    lines = [
        f"# Draft: {finding['bug_type']} in {where['function']} ({target.name})",
        "",
        "Status: waiting for human",
        f"Patch: {check['verdict']}",
        "",
        "A machine wrote this draft. Nothing was sent to anyone. A person has to read the proof,",
        "the patch and the checks before any of it leaves this computer.",
        "",
        "## Target",
        f"- name: {target.name} ({target.kind})",
        f"- source: {target.source}",
        f"- license: {target.license}",
    ]
    if target.kind == "oss":
        lines += [
            f"- commit: {target.commit}",
            f"- security policy: {target.security_policy}",
            f"- disclosure contact: {target.disclosure_contact}",
        ]
    lines += [
        "",
        "## Finding",
        f"- where: {where['file']}:{where['line']} in {where['function']}",
        f"- signature: {finding['signature']}",
        f"- found by: {finding['found_by']}",
        f"- build: {finding.get('bits', 64)}-bit",
    ]
    if claim:
        lines += [
            f"- the model's claim: {claim['bug_class']} at {claim['file']}:{claim['line']} in {claim['function']},"
            f" confidence {claim['confidence']}",
            f"- the model's reason: {claim['why']}",
            f"- claim against crash: {MATCH.get(claim.get('match', ''), 'no crash from the model input')}",
        ]
    size = len(finding["input_hex"]) // 2
    lines += [
        "",
        "## Proof",
        f"This {size} byte input stops the sanitizer build with the report below. It shows the bug exists.",
        "It is a failing test input, nothing more.",
        "",
        FENCE,
        finding["input_hex"][:2048] + (" ..." if size > 1024 else ""),
        FENCE,
        "",
        FENCE,
        finding["report"].split("Shadow bytes around")[0].strip()[-5000:],
        FENCE,
        "",
        "## Proposed patch",
        fix["explanation"].strip() or "(the model gave no explanation)",
        "",
        FENCE + "diff",
        fix["diff"].strip() or "(no change)",
        FENCE,
        "",
        "## Checks",
    ]
    names = {
        "builds": "patched source builds",
        "crash_gone": "the original input no longer crashes",
        "benign_identical": "benign tests print byte-identical output",
        "fuzz_clean": "fuzzing from the crash input finds no crash that this patch has to answer for",
        "variants_clean": "mutated variants of the crash input do not crash, other findings left out",
    }
    lines += [f"- {'pass' if check['checks'].get(key) else 'FAIL'}: {text}" for key, text in names.items()]
    lines += [f"- flag: {flag}" for flag in check["flags"]]
    if proved:
        lines += bounded_proof(proved)
    lines += [
        "",
        "## For the reviewer",
        "- Does the patch remove the cause, or only stop this one input?",
        "- Does it change what valid files do? The benign tests are few.",
        "- Passing every check above still leaves a real chance the patch is wrong.",
        "",
    ]
    return "\n".join(lines)
