"""Stage 5, bound: try to prove a machine-checked patch with CBMC, up to a stated input size.

CBMC is a bounded model checker: it turns the C code into one big logic formula and asks a solver
whether ANY input, up to a size limit, can break a memory rule. Fuzzing tries some inputs. This
tries all of them, but only up to the limit.

A model writes the small proof harness that sets up the open input. The harness is not trusted:

- Run on the ORIGINAL source it must make CBMC report a violation. A harness that passes on the
  code that has the bug proves nothing, and is thrown away.
- Unwinding assertions are on: a loop bound that is too small is an error, not a silent pass.
- Every assumption is taken out of the harness text and out of CBMC's output and listed.

- A harness may not define macros, because a macro can swap out the code under test.

Outcomes: "proved" (up to N bytes), "refuted" (CBMC shows an input that breaks the patched code
under this harness) or "not decided". None of them replaces the human review label. N is the
number the harness declares. What the harness really leaves open is for the reviewer to read.
"""

from __future__ import annotations

import re
import shutil
import tempfile
from pathlib import Path
from typing import Any

from crashproof import mac, model
from crashproof.scope import Target

PROVED, REFUTED, NOT_DECIDED = "proved", "refuted", "not decided"
SECONDS = 60  # per CBMC run
ATTEMPTS = 2
MAX_UNWIND = 600
PROPERTY = re.compile(r"^\[(\S+)\] (.+): (SUCCESS|FAILURE|UNKNOWN|ERROR)$", re.M)

SCHEMA = {
    "type": "object",
    "properties": {"harness": {"type": "string"}, "covers": {"type": "string"}},
    "required": ["harness", "covers"],
}

PROMPT = """The C project in the current directory was just patched to fix a memory-safety bug.
The sanitizer report of the bug, from before the patch:

<sanitizer_report>
{report}
</sanitizer_report>

The patch:

<patch>
{diff}
</patch>

Write a proof harness for the bounded model checker CBMC. The aim is to show that the patched code
has no out-of-bounds access, no bad pointer use and no signed overflow, for EVERY input up to a
size you choose.

How the harness is used:
- One C file with the entry point `void proof(void)`. It is compiled together with every .c file
  here except main.c, with this folder on the include path. To reach a static function, #include
  its .c file in the harness: that file is then left out of the separate compile.
- It must contain `#define PROOF_BYTES n`, the number of input bytes it leaves open, and
  `#define PROOF_UNWIND k`, the loop bound CBMC is run with (--unwind k).
- Leave the input open: declare the buffer and its length without initialising them and limit the
  length with __CPROVER_assume(len <= PROOF_BYTES).
- CBMC runs with --bounds-check --pointer-check --pointer-overflow-check --signed-overflow-check
  --div-by-zero-check --unwinding-assertions. A loop that can run more often than PROOF_UNWIND
  fails the run, so choose PROOF_UNWIND above the longest loop your PROOF_BYTES allows.
- Each run gets {seconds} seconds and 3 GB. A harness that feeds a whole file to the top-level
  parser usually does not finish in that budget once more than about ten bytes are open. Prefer
  the smallest function that still contains both the patched lines and the line that crashed, and
  set up its arguments by calling the project's own functions, the way the real caller does.
- For a FILE * use fopen("/dev/null", "w") and assume the result is not NULL.

The harness itself is checked:
- It is first run on the ORIGINAL source, before the patch. There CBMC must find the bug. A harness
  that passes on the original proves nothing and is thrown away. So the open input must be large
  enough to reach the bug, and nothing may assume the bug away.
- The same file is then run on the patched source. Do not copy sizes, checks or code from either
  version into the harness: call the project's functions, so that the harness sees the difference.
- Every __CPROVER_assume line is shown to the human reviewer as an assumption. Use as few as you
  can, and only ones the real callers guarantee.
- The harness may drive the project's code but not change it. No #define other than PROOF_BYTES
  and PROOF_UNWIND (use an enum for your own constants), no #undef, and no stand-in for a project
  function or a libc function. A harness with other macros is thrown away.

Reply with the harness and one or two sentences that say what it covers and what it leaves out.{feedback}"""

RETRY = """

Your earlier harness did not settle it. The result was: {reason}

<earlier_harness>
{harness}
</earlier_harness>

Write a better one."""


def read_cbmc(result: dict[str, Any]) -> dict[str, Any]:
    """Sort CBMC's failed properties into real violations, loop bounds that were too small, and missing bodies."""
    failed = [(name, text) for name, text, status in PROPERTY.findall(result["output"]) if status == "FAILURE"]
    unwinding = [f"{name}: {text}" for name, text in failed if ".unwind." in name or ".recursion" in name]
    no_body = sorted({name.rpartition(".")[2] for name, _ in failed if ".no-body." in name})
    violations = [(name, text) for name, text in failed if ".no-body." not in name and f"{name}: {text}" not in unwinding]
    if result["killed"]:
        status, why = "stopped", f"CBMC was stopped ({result['killed']} limit)"
    elif result["exit"] not in (0, 10) or not PROPERTY.search(result["output"]):
        status, why = "error", "CBMC could not check the harness: " + (result["log"] or result["output"])[-600:].strip()
    elif violations:
        status, why = "violation", f"{len(violations)} violated, first: {violations[0][0]}: {violations[0][1]}"
    elif unwinding:
        status, why = "unwinding", "the loop bound is too small: " + unwinding[0]
    else:
        status, why = "pass", "every property holds"
    trace = ""
    if violations:
        block = result["output"].partition(f"Trace for {violations[0][0]}:")[2].split("\nTrace for ")[0].split("\n** ")[0]
        rows = [row for row in block.strip().splitlines() if row.strip()]
        trace = "\n".join(rows[:12] + (["..."] if len(rows) > 30 else []) + rows[12:][-18:])
    return {
        "status": status,
        "why": why,
        "violations": [f"{name}: {text}" for name, text in violations],
        "functions": sorted({name.split(".")[0] for name, _ in violations}),
        "no_body": no_body,
        "trace": trace,
    }


def decide(before: dict[str, Any], after: dict[str, Any], crash_functions: list[str]) -> tuple[str, str]:
    """The outcome and its reason, from CBMC's reading of the original and of the patched source."""
    if before["status"] != "violation":
        return NOT_DECIDED, "the harness proves nothing: on the original source it gave '" + before["why"] + "'"
    if not set(before["functions"]) & set(crash_functions):
        where = ", ".join(before["functions"])
        return NOT_DECIDED, f"on the original source the harness fails in {where}, not where the sanitizer crashed"
    if after["status"] == "pass":
        return PROVED, "the original source fails under this harness and the patched source passes"
    if after["status"] == "violation":
        return REFUTED, "the patched source still breaks a rule under this harness: " + after["why"]
    return NOT_DECIDED, "on the patched source: " + after["why"]


def number(harness: str, name: str) -> int:
    found = re.search(rf"^\s*#\s*define\s+{name}\s+\(?(\d+)", harness, re.M)
    return int(found.group(1)) if found else 0


def macros(harness: str) -> list[str]:
    """Macros of a harness other than its two bounds. A macro can swap out the code under test, so none are allowed."""
    found = re.findall(r"^\s*#\s*(?:define|undef)\s+(\w+)", harness, re.M)
    return [name for name in found if name not in ("PROOF_BYTES", "PROOF_UNWIND")]


def check_harness(target: Target, patched: dict[str, str], harness: str, crash_functions: list[str]) -> dict[str, Any]:
    """Run one harness on the original and on the patched source and decide."""
    size, unwind = number(harness, "PROOF_BYTES"), min(number(harness, "PROOF_UNWIND"), MAX_UNWIND)
    result: dict[str, Any] = {"bytes": size, "unwind": unwind, "harness": harness, "counterexample": "", "original": ""}
    result["assumptions"] = [line.strip() for line in harness.splitlines() if "__CPROVER_assume" in line]
    if not size or not unwind:
        return {**result, "outcome": NOT_DECIDED, "reason": "the harness does not define PROOF_BYTES and PROOF_UNWIND"}
    if macros(harness):
        changed = ", ".join(macros(harness))
        return {
            **result,
            "outcome": NOT_DECIDED,
            "reason": f"the harness defines macros ({changed}), which can replace the code under test",
        }
    files = {
        **mac.tree(target.src, "orig/"),
        **{"patched/" + name: text.encode() for name, text in patched.items()},
        "proof.c": harness.encode(),
    }
    included = [Path(name).name for name in re.findall(r'#\s*include\s+"([^"]+\.c)"', harness)]
    steps = [
        {"op": "cbmc", "src": src, "harness": "proof.c", "unwind": unwind, "leave_out": included, "seconds": SECONDS}
        for src in ("orig", "patched")
    ]
    before, after = (read_cbmc(r) for r in mac.run_job(files, steps, wall=2 * SECONDS + 300))
    outcome, reason = decide(before, after, crash_functions)
    bodies = sorted(set(before["no_body"] + after["no_body"]))
    if bodies:
        result["assumptions"].append("functions with no source here may return anything and change nothing: " + ", ".join(bodies))
    result["original"] = before["why"]
    result["counterexample"] = after["trace"] if outcome == REFUTED else ""
    return {**result, "outcome": outcome, "reason": reason}


def bound(target: Target, patched: dict[str, str], finding: dict[str, Any], diff: str, model_name: str) -> dict[str, Any]:
    """Ask for a harness, check it, and ask once more if nothing was decided."""
    crash_functions = [frame["function"] for frame in finding["frames"][:3]]
    feedback = ""
    result: dict[str, Any] = {}
    earlier: list[str] = []
    for attempt in range(1, ATTEMPTS + 1):
        work = Path(tempfile.mkdtemp(prefix="cp-")) / "src"
        work.mkdir()
        for name, text in patched.items():
            (work / name).write_text(text, encoding="utf-8")
        try:
            prompt = PROMPT.format(
                report=finding["report"].split("Shadow bytes around")[0][-4000:], diff=diff, seconds=SECONDS, feedback=feedback
            )
            answer = model.ask(prompt, model_name, work, "Read,Grep,Glob", schema=SCHEMA)["structured_output"]
        finally:
            shutil.rmtree(work.parent, ignore_errors=True)
        harness = re.sub(r"^```\w*\n|\n```\s*$", "", answer["harness"].strip()) + "\n"
        result = check_harness(target, patched, harness, crash_functions)
        result.update(model=model_name, covers=answer["covers"], attempts=attempt, earlier_attempts=earlier[:])
        if result["outcome"] != NOT_DECIDED:
            break
        earlier.append(result["reason"])
        feedback = RETRY.format(reason=result["reason"], harness=harness)
    return result
