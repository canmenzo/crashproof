"""Stage 1, scan: a model reads the source and claims bugs. Claims are not findings yet."""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path
from typing import Any

from crashproof import model
from crashproof.scope import Target

BUG_CLASSES = [
    "heap-buffer-overflow",
    "stack-buffer-overflow",
    "global-buffer-overflow",
    "out-of-bounds-read",
    "use-after-free",
    "double-free",
    "integer-overflow",
    "null-dereference",
    "uninitialized-memory",
    "other",
]

SCHEMA = {
    "type": "object",
    "properties": {
        "claims": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "file": {"type": "string"},
                    "line": {"type": "integer"},
                    "function": {"type": "string"},
                    "bug_class": {"type": "string", "enum": BUG_CLASSES},
                    "why": {"type": "string"},
                    "confidence": {"type": "number"},
                    "input_hex": {"type": "string"},
                    "input_script": {"type": "string"},
                },
                "required": ["file", "line", "function", "bug_class", "why", "confidence"],
            },
        }
    },
    "required": ["claims"],
}

PROMPT = """You are doing a defensive code review of the C project in the current directory, for its maintainer.
Look for memory-safety bugs: reads or writes outside a buffer, use after free, double free,
integer overflow that leads to a bad allocation or index, null dereference, heap memory that is read or
handed to the caller before anything was written to it.

How input reaches the code: the project is compiled together with this test harness, and the
harness is called with the raw bytes of one input file.

<harness>
{harness}
</harness>

Report everything you would tell the maintainer, one claim per issue. Include issues you are not
sure about and say so through the confidence. For every claim give:
- file, line and function where the bad memory access happens
- bug_class
- why: two or three sentences, naming the check that is missing or wrong
- confidence: your honest probability, 0 to 1, that a crafted input really triggers this. It will be
  compared with what happens: of all your claims at 0.3, about three in ten should turn out real.
- a test input that reaches it through the harness, as your best attempt. Give either input_hex
  (the exact bytes as hex) or input_script (a short Python 3 script, standard library only, that
  writes the bytes with sys.stdout.buffer.write). Use the script when the input is long or needs
  arithmetic.

The code is also built for 32-bit machines, where size_t, long and pointers have 4 bytes, and your input
is tried there too. Look at every size and offset with both widths. A bug that needs 4 byte sizes is a
real one: claim it, and say so in why. The 32-bit run also reports heap memory that is read before it was
written. For that, name the function that reads it.

The project may contain no bugs at all. In that case return an empty list.
Each claim is checked afterwards: the project is built with AddressSanitizer and UBSan and run on
your input. A claim is proven only when the sanitizer report lands in the function you named."""


def copy_source(target: Target) -> Path:
    """A throwaway copy of src/ in the temp folder. Nothing else about the target is visible there."""
    work = Path(tempfile.mkdtemp(prefix="cp-")) / "src"
    shutil.copytree(target.src, work)
    return work


def scan(target: Target, model_name: str) -> dict[str, Any]:
    work = copy_source(target)
    try:
        prompt = PROMPT.format(harness=target.harness.read_text(encoding="utf-8"))
        result = model.ask(prompt, model_name, work, "Read,Grep,Glob", schema=SCHEMA)
    finally:
        shutil.rmtree(work.parent, ignore_errors=True)
    return {"model": model_name, "claims": result["structured_output"]["claims"]}
