"""A published fix as the start of a scan: is it complete, and is the same mistake elsewhere?

The fix is a commit in a local clone, and the target already contains it. Every input aimed at the fix also runs
on the code with the fix taken out. An input that crashes neither version says nothing about the fix.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath
from typing import Any

from crashproof.prove import prove
from crashproof.scope import ScopeError, Target

NOT_SHOWN = "nothing shown about the fix"


@dataclass(frozen=True)
class Fix:
    text: str  # the commit message and the diff
    before: dict[str, bytes]  # the target's files with the fix taken out. Empty when that is not possible


def git(repo: Path, *args: str) -> bytes:
    """protocol.allow=never: git must not fetch what a partial clone lacks."""
    done = subprocess.run(["git", "-C", str(repo), "-c", "protocol.allow=never", *args], capture_output=True)
    if done.returncode:
        raise ScopeError(f"{repo}: {done.stderr.decode('utf-8', 'replace').strip()[-300:]}")
    return done.stdout


def same_file(path: str, names: list[str]) -> str | None:
    """The target's file for a path in the repository: the same name, and the most folders in common."""

    def common(name: str) -> int:
        pairs = zip(reversed(PurePosixPath(path).parts), reversed(PurePosixPath(name).parts), strict=False)
        return next((i for i, (a, b) in enumerate(pairs) if a != b), len(PurePosixPath(name).parts))

    best = max(names, key=common, default="")
    return best if best and common(best) else None


def take_out(now: bytes, fixed: bytes, old: bytes) -> bytes | None:
    """Today's file without the fix, merged by git, or None when later changes are in the way."""
    with tempfile.TemporaryDirectory(prefix="cp-") as folder:
        for name, data in (("now", now), ("fixed", fixed), ("old", old)):
            (Path(folder) / name).write_bytes(data)
        done = subprocess.run(["git", "merge-file", "-p", "-q", "now", "fixed", "old"], cwd=folder, capture_output=True)
    return None if done.returncode else done.stdout


def read_fix(target: Target, repo: Path, commit: str) -> Fix:
    if not re.fullmatch(r"[0-9a-f]{7,40}", commit):
        raise ScopeError(f"{commit!r}: name the fix by its commit hash")
    both = [f"{commit}^1", commit]
    message = git(repo, "log", "-1", "--format=%B", commit)
    diff = git(repo, "diff", "--no-ext-diff", "--no-textconv", *both)
    changes = git(repo, "diff", "--raw", "-z", "--no-abbrev", "--no-renames", *both).decode("utf-8", "replace").split("\0")
    names = [p.relative_to(target.src).as_posix() for p in target.src.rglob("*") if p.is_file()]
    before: dict[str, bytes | None] = {}
    for change, path in zip(changes[::2], changes[1::2], strict=False):
        _, _, old, new, status = change.split()
        name = same_file(path, names)
        if name and status == "M":
            now = (target.src / name).read_bytes()
            before[name] = take_out(now, git(repo, "cat-file", "blob", new), git(repo, "cat-file", "blob", old))
    if not before:
        raise ScopeError(f"{target.name}: the fix changes no file that is in src/")
    if all(data == (target.src / name).read_bytes() for name, data in before.items()):
        raise ScopeError(f"{target.name}: src/ does not contain this fix")
    whole = {name: data for name, data in before.items() if data is not None}
    return Fix((message + b"\n" + diff).decode("utf-8", "replace"), whole if len(whole) == len(before) else {})


def no_build(which: str, proof: dict[str, Any]) -> dict[str, str]:
    log = proof["build_log"]
    return {"verdict": f"{NOT_SHOWN}: {which} does not build ({log.strip().rpartition(chr(10))[2]})", "build_log": log}


def place(signature: str) -> str:
    """Where a crash is, without its type: one bug can be an overflow, a bus error or a segv by chance."""
    return signature.partition(" in ")[2]


def check_fix(target: Target, fix: Fix, proof: dict[str, Any]) -> dict[str, Any]:
    """The fix's inputs on the code before it, next to what they did on the code of today."""
    claims = proof["claims"]
    leads = [i for i, c in enumerate(claims) if c["question"] == "sibling" and not c["proven"]]
    aimed = [i for i, c in enumerate(claims) if c["question"] == "fix"]
    result: dict[str, Any] = {"inputs": [], "leads": leads}
    if not proof["build_ok"]:
        return {**no_build("the target", proof), **result}
    if not fix.before:
        return {"verdict": f"{NOT_SHOWN}: later changes are in the way of taking it out", **result}
    with tempfile.TemporaryDirectory(prefix="cp-") as folder:
        old = replace(target, dir=Path(folder))
        shutil.copytree(target.src, old.src)
        shutil.copy(target.harness, old.harness)
        for name, data in fix.before.items():
            (old.src / name).write_bytes(data)
        was = prove(old, [claims[i] for i in aimed], 1)
    if not was["build_ok"]:
        return {**no_build("the code before it", was), **result}
    result["inputs"] = [
        {"claim": i, "before": b["signature"], "after": claims[i]["signature"]} for i, b in zip(aimed, was["claims"], strict=True)
    ]
    still = sum(claims[i]["proven"] for i in aimed)
    old_places = {place(i["before"]) for i in result["inputs"] if i["before"]}
    # Two callers of one helper crash at the same place, so without a proven claim this may be a sibling's crash.
    others = {i["after"] for i in result["inputs"] if i["after"]}
    others |= {signature for signature in proof["fuzz_signatures"] if place(signature) in old_places}
    stopped = sum(bool(i["before"]) and not i["after"] for i in result["inputs"])
    if still:
        verdict = f"not complete: {still} of {len(aimed)} inputs aimed at the fix crash the code that has it"
    elif others:
        verdict = f"unclear: the code that has the fix crashes too, the old bug or a sibling: {', '.join(sorted(others))}"
    elif stopped:
        verdict = f"no hole found: all {stopped} inputs that crash the code before the fix no longer do"
    else:
        verdict = f"{NOT_SHOWN}: no input crashed the code before it"
    return {"verdict": verdict, **result}
