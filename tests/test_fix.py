"""A scan that starts from a published fix: is the fix complete, and is the same mistake elsewhere?"""

import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from test_bits32 import HEAD as HEADERS
from test_bits32 import claim, make

from crashproof import fix as fix_module
from crashproof import model
from crashproof.fix import NOT_SHOWN, check_fix, read_fix
from crashproof.prove import prove
from crashproof.scan import FIX_FILE, scan
from crashproof.scope import ScopeError, Target

on_the_mac = pytest.mark.skipif(sys.platform != "darwin", reason="builds and runs C code, which only happens on macOS")

# Both functions copy a length byte's worth of data into a small buffer. The fix checks the name for plain
# records only, and nobody looked at the label.
OLD = """
static char *volatile out;
__attribute__((noinline)) static int read_name(const uint8_t *data, size_t size)
{
    if (size < 3 || size < 3 + (size_t)data[2])
        return 1;
    out = malloc(8);
    memcpy(out, data + 3, data[2]);
    free(out);
    return 0;
}

__attribute__((noinline)) static int read_label(const uint8_t *data, size_t size)
{
    if (size < 3 || size < 3 + (size_t)data[2])
        return 1;
    out = malloc(8);
    memcpy(out, data + 3, data[2]);
    free(out);
    return 0;
}

int parse(const uint8_t *data, size_t size)
{
    if (size < 1)
        return 1;
    return data[0] == 'L' ? read_label(data, size) : read_name(data, size);
}
"""
HALF = OLD.replace("        return 1;\n", "        return 1;\n    if (data[1] == 0 && data[2] > 8)\n        return 1;\n", 1)
FULL = HALF.replace("data[1] == 0 && ", "")
LONG = bytes([20]) + bytes(20)
OLD_INPUT = b"N\x00" + LONG
OTHER_KIND = b"N\x01" + LONG
LABEL = b"L\x00" + LONG


def git(repo: Path, *args: str) -> str:
    who = ["-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "core.autocrlf=false"]
    done = subprocess.run(["git", "-C", str(repo), *who, *args], check=True, capture_output=True, text=True)
    return done.stdout.strip()


def commit(repo: Path, code: bytes) -> str:
    (repo / "lib").mkdir(exist_ok=True)
    (repo / "lib" / "table.c").write_bytes(code)
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "Check the name length")
    return git(repo, "rev-parse", "HEAD")


def history(tmp_path: Path, now: str, *versions: str) -> tuple[Target, Path, str]:
    """A target with the code of today, and a repository whose last commit is the fix."""
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-q")
    fixed = [commit(repo, code.encode()) for code in versions][-1]
    (tmp_path / "target").mkdir()
    target = make(tmp_path / "target", "")
    (target.src / "table.c").write_bytes(now.encode())
    return target, repo, fixed


def asked(question: str, function: str, data: bytes) -> dict[str, Any]:
    return {**claim(data), "function": function, "question": question, "why": "no check"}


def test_the_fix_is_taken_out_of_code_that_has_changed_since(tmp_path: Path) -> None:
    later = "/* newer */\n" + FULL
    target, repo, fixed = history(tmp_path, later, OLD, FULL)
    fix = read_fix(target, repo, fixed)
    assert fix.before == {"table.c": ("/* newer */\n" + OLD).encode()}
    assert "Check the name length" in fix.text and "+    if (data[2] > 8)" in fix.text


def test_a_fix_that_cannot_be_taken_out_is_still_scanned(tmp_path: Path) -> None:
    target, repo, fixed = history(tmp_path, FULL.replace("data[2] > 8", "data[2] > sizeof(name)"), OLD, FULL)
    fix = read_fix(target, repo, fixed)
    assert fix.before == {} and fix.text
    assert check_fix(target, fix, {"build_ok": True, "claims": []})["verdict"].startswith(NOT_SHOWN)


def test_a_fix_the_target_does_not_have_is_refused(tmp_path: Path) -> None:
    target, repo, fixed = history(tmp_path, OLD, OLD, FULL)
    with pytest.raises(ScopeError, match="does not contain"):
        read_fix(target, repo, fixed)
    (target.src / "table.c").rename(target.src / "other.c")
    with pytest.raises(ScopeError, match="no file"):
        read_fix(target, repo, fixed)
    for bad in ("main", "--output=x", "0" * 40):
        with pytest.raises(ScopeError):
            read_fix(target, repo, bad)


def test_the_model_sees_the_fix_and_marks_each_claim_with_its_question(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, Any] = {}

    def ask(prompt: str, name: str, work: Path, tools: str, schema: dict[str, Any]) -> dict[str, Any]:
        files = {p.name: p.read_text(encoding="utf-8") for p in work.iterdir()}
        seen.update(prompt=prompt, files=files, item=schema["properties"]["claims"]["items"])
        return {"structured_output": {"claims": []}}

    monkeypatch.setattr(model, "ask", ask)
    target = make(tmp_path, FULL)
    scan(target, "sonnet", "the diff \u00e9")
    assert seen["files"][FIX_FILE] == "the diff \u00e9" and FIX_FILE in seen["prompt"]
    assert "question" in seen["item"]["required"]
    scan(target, "sonnet")
    assert FIX_FILE not in seen["files"] and FIX_FILE not in seen["prompt"]
    assert "question" not in seen["item"]["properties"]


@on_the_mac
def test_half_a_fix_is_shown_to_be_incomplete_and_an_unproven_sibling_stays_a_lead(tmp_path: Path) -> None:
    target, repo, fixed = history(tmp_path, HEADERS + HALF, HEADERS + OLD, HEADERS + HALF)
    claims = [
        asked("fix", "read_name", OLD_INPUT),
        asked("fix", "read_name", OTHER_KIND),
        asked("sibling", "read_label", LABEL),
        asked("sibling", "parse", b"L\x00\x01a"),
    ]
    proof = prove(target, claims, 1)
    result = check_fix(target, read_fix(target, repo, fixed), proof)
    assert result["verdict"].startswith("not complete: 1 ")
    name = "heap-buffer-overflow in read_name"
    assert [(i["before"], i["after"]) for i in result["inputs"]] == [(name, ""), (name, name)]
    assert [c["proven"] for c in proof["claims"]] == [False, True, True, False]
    assert result["leads"] == [3], "only the sibling that did not crash"


@on_the_mac
def test_a_fix_counts_as_holding_only_when_the_old_code_crashed(tmp_path: Path) -> None:
    target, repo, fixed = history(tmp_path, HEADERS + FULL, HEADERS + OLD, HEADERS + FULL)
    fix = read_fix(target, repo, fixed)
    proof = prove(target, [asked("fix", "read_name", OLD_INPUT), asked("fix", "read_name", OTHER_KIND)], 1)
    assert check_fix(target, fix, proof)["verdict"].startswith("no hole found: all 2 ")
    harmless = {**proof, "claims": [asked("fix", "read_name", b"N\x00\x01a") | {"proven": False, "signature": ""}]}
    assert check_fix(target, fix, harmless)["verdict"].startswith(NOT_SHOWN)
    failed = {**proof, "build_ok": False, "build_log": "warning\nthe build was stopped: timeout"}
    assert check_fix(target, fix, failed)["verdict"].endswith("does not build (the build was stopped: timeout)")


def test_a_crash_that_proves_no_claim_is_neither_a_hole_nor_a_clean_result(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """f may be a helper that the fixed function and a sibling both call, so its name does not settle it."""
    target, repo, fixed = history(tmp_path, FULL, OLD, FULL)

    def verdict(before: str, after: str, *fuzz: str) -> str:
        monkeypatch.setattr(fix_module, "prove", lambda *a: {"build_ok": True, "claims": [{"signature": before}]})
        claims = [{"question": "fix", "proven": False, "signature": after}]
        proof = {"build_ok": True, "claims": claims, "fuzz_signatures": fuzz}
        return str(check_fix(target, read_fix(target, repo, fixed), proof)["verdict"])

    assert verdict("heap-buffer-overflow in f < g", "segv in f < g").startswith("unclear")
    assert verdict("heap-buffer-overflow in f < g", "segv in h < g").startswith("unclear")
    assert verdict("heap-buffer-overflow in f < g", "").startswith("no hole found")
    assert verdict("heap-buffer-overflow in f < g", "", "bus in f < g").startswith("unclear")
    assert verdict("heap-buffer-overflow in f < g", "", "bus in h < g").startswith("no hole found")
    assert verdict("", "", "bus in f < g").startswith(NOT_SHOWN)
