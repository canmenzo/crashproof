"""The brain: one headless Claude Code call. The claude CLI has to be signed in.

The model gets a throwaway copy of the source as its working directory and
only the tools named by the caller. Permissions are never bypassed.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

from crashproof import ledger


class ModelUnavailable(Exception):
    """Usage limit, overload, timeout or a broken answer. Back off and try again later."""


def ask(
    prompt: str,
    model: str,
    cwd: Path,
    tools: str,
    schema: dict[str, Any] | None = None,
    edit: bool = False,
    timeout: float = 1200,
) -> dict[str, Any]:
    """Returns the CLI's result object. With a schema, the answer is in result['structured_output']."""
    if re.search(r"\d", model):
        raise ValueError(f"{model!r}: name a model family such as sonnet or opus, never a version")
    exe = shutil.which("claude")
    if not exe:
        raise ModelUnavailable("the claude CLI is not on PATH")
    cmd = [exe, "-p", prompt, "--model", model, "--setting-sources", "", "--strict-mcp-config"]
    cmd += ["--no-session-persistence", "--output-format", "json", "--tools", tools]
    if schema:
        cmd += ["--json-schema", json.dumps(schema)]
    if edit:
        cmd += ["--permission-mode", "acceptEdits"]
    start = time.monotonic()
    error = ""
    result: dict[str, Any] = {}
    try:
        proc = subprocess.run(cmd, cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout)
        result = json.loads(proc.stdout.decode("utf-8", "replace"))
        if proc.returncode != 0 or result.get("is_error") or (schema and "structured_output" not in result):
            error = str(result.get("result") or result.get("subtype") or "model call failed")[:300]
    except subprocess.TimeoutExpired:
        error = f"no answer in {timeout:.0f}s"
    except json.JSONDecodeError:
        error = "the CLI did not return JSON: " + proc.stderr.decode("utf-8", "replace")[-300:]
    seconds = round(time.monotonic() - start, 1)
    ledger.log("model", model=model, seconds=seconds, ok=not error, cost_usd=result.get("total_cost_usd", 0))
    if error:
        raise ModelUnavailable(error)
    return result
