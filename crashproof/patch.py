"""Stage 3, patch: a model edits a throwaway copy of the source, given the sanitizer report."""

from __future__ import annotations

import difflib
import shutil
from typing import Any

from crashproof import model
from crashproof.scan import copy_source
from crashproof.scope import Target

PROMPT = """The small C project in the current directory has a memory-safety bug. A sanitizer report
from a failing test input is below. Fix the root cause by editing the source files here.

Rules:
- Valid inputs must behave exactly as before: same output, same return codes.
- Do not reject or cut short inputs that were handled correctly before.
- Make the smallest change that removes the bug, not only this one input's symptom.
- Do not add files. Do not touch the harness.
When you are done, reply with one short paragraph that explains the bug and your fix.

How input reaches the code:
<harness>
{harness}
</harness>

<sanitizer_report>
{report}
</sanitizer_report>

The failing input is {size} bytes. Its first bytes as hex: {head}"""


def patch(target: Target, finding: dict[str, Any], model_name: str) -> dict[str, Any]:
    """Returns the patched files, a unified diff and the model's explanation."""
    work = copy_source(target)
    try:
        prompt = PROMPT.format(
            harness=target.harness.read_text(encoding="utf-8"),
            report=finding["report"].split("Shadow bytes around")[0][-6000:],
            size=len(finding["input_hex"]) // 2,
            head=finding["input_hex"][:512],
        )
        result = model.ask(prompt, model_name, work, "Read,Grep,Glob,Edit", edit=True)
        after = {p.name: p.read_text(encoding="utf-8") for p in sorted(work.glob("*")) if p.is_file()}
    finally:
        shutil.rmtree(work.parent, ignore_errors=True)
    diff: list[str] = []
    for name, text in after.items():
        original = target.src / name
        before = original.read_text(encoding="utf-8") if original.exists() else ""
        diff += difflib.unified_diff(before.splitlines(True), text.splitlines(True), "a/" + name, "b/" + name)
    return {"model": model_name, "files": after, "diff": "".join(diff), "explanation": str(result.get("result", ""))}
