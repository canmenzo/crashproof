import sys
from typing import Any

import pytest

from crashproof.ledger import ROOT
from crashproof.prove import prove
from crashproof.scope import load_target
from crashproof.verify import MACHINE_CHECKED, REJECTED, judge, mutate, sort_crashes, verify

on_mac = pytest.mark.skipif(sys.platform != "darwin", reason="builds and runs C code, which only happens on macOS")
ALL_GOOD = {"builds": True, "crash_gone": True, "benign_identical": True, "fuzz_clean": True, "variants_clean": True}


def test_mutate_is_repeatable_and_really_changes_the_input() -> None:
    data = bytes(range(40))
    variants = mutate(data)
    assert variants == mutate(data) and len(variants) == 200
    assert mutate(data, seed=2) != variants
    assert sum(v != data for v in variants) > 190
    assert len({len(v) for v in variants}) > 10, "some shorter, some longer"
    assert mutate(b"", count=5)


def test_all_checks_passing_is_still_not_called_fixed() -> None:
    verdict, flags = judge(ALL_GOOD)
    assert verdict == MACHINE_CHECKED == "machine-checked, needs human review"
    assert flags == [] and "fixed" not in verdict


@pytest.mark.parametrize("failing", ["crash_gone", "benign_identical", "fuzz_clean", "variants_clean", "builds"])
def test_any_failing_check_rejects(failing: str) -> None:
    assert judge({**ALL_GOOD, failing: False})[0] == REJECTED


def test_crash_gone_but_benign_output_changed_is_flagged_as_symptom_hiding() -> None:
    verdict, flags = judge({**ALL_GOOD, "benign_identical": False})
    assert verdict == REJECTED and any("symptom hiding" in flag for flag in flags)


def test_crash_gone_but_neighbours_still_crash_is_flagged_as_incomplete() -> None:
    verdict, flags = judge({**ALL_GOOD, "variants_clean": False})
    assert verdict == REJECTED and any("incomplete" in flag for flag in flags)


def test_the_other_bug_is_recognised_by_its_place_whatever_the_sanitizer_calls_it() -> None:
    """The unpatched build crashes on the patched bug first, so only the place tells whose crash this is."""

    def report(bug: str, function: str, root: str) -> str:
        frames = f"    #0 0x1 in {function} {root}/print.c:57:21\n    #1 0x2 in dump {root}/font.c:85:9\n"
        return f"ERROR: AddressSanitizer: {bug}\n{frames}\nSUMMARY: AddressSanitizer: {bug} {root}/print.c:57:21"

    def found(bug: str, function: str) -> dict[str, Any]:
        crash = {"stderr": report(bug, function, "patched"), "baseline_stderr": report("heap-buffer-overflow", "plot", "orig")}
        return {"saved": 1, "crashes": [crash]}

    elsewhere = frozenset({"heap-buffer-overflow in print_pair < dump"})
    for bug in ("heap-buffer-overflow", "BUS", "SEGV"):
        assert sort_crashes(found(bug, "print_pair"), elsewhere) == ([], 1)
    assert sort_crashes(found("BUS", "plot"), elsewhere) == (["bus in plot < dump"], 0)


def source(name: str) -> dict[str, str]:
    return {p.name: p.read_text(encoding="utf-8") for p in sorted(load_target(name).src.glob("*"))}


@pytest.fixture(scope="module")
def crash() -> bytes:
    """A real crashing input for the buggy message catalog (t11), found by the fuzzer."""
    proof = prove(load_target("t11"), [], 10)
    planted = [f for f in proof["findings"] if f["frames"] and f["frames"][0]["function"] == "print_text"]
    if not planted:
        pytest.skip("the fuzzer did not reach the bug in time")
    return bytes.fromhex(planted[0]["input_hex"])


@on_mac
def test_the_proper_fix_passes_every_check(crash: bytes) -> None:
    result = verify(load_target("t11"), source("t04"), crash, 8)
    assert result["checks"] == ALL_GOOD
    assert result["verdict"] == MACHINE_CHECKED and result["flags"] == []


@on_mac
def test_a_patch_that_hides_the_symptom_is_rejected(crash: bytes) -> None:
    patched = source("t11")
    marker = '    fprintf(out, "%5u %-7s ", id, kind_names[kind]);\n'
    assert marker in patched["mcat.c"]
    patched["mcat.c"] = patched["mcat.c"].replace(marker, "    if (length > 0)\n        return MCAT_OK;\n" + marker)
    result = verify(load_target("t11"), patched, crash, 8)
    assert result["checks"]["crash_gone"], "the early return does make the crash go away"
    assert not result["checks"]["benign_identical"] and result["benign_changed"]
    assert result["verdict"] == REJECTED
    assert any("symptom hiding" in flag for flag in result["flags"])


@on_mac
def test_a_patch_that_blocks_only_the_one_input_is_rejected(crash: bytes) -> None:
    patched = source("t11")
    listed = ", ".join(str(b) for b in crash)
    block = (
        f"    static const uint8_t blocked[] = {{ {listed} }};\n"
        "    if (len == sizeof(blocked) && memcmp(data, blocked, len) == 0)\n"
        "        return MCAT_ERR_RANGE;\n"
    )
    marker = "    char lang[3];\n"
    assert marker in patched["mcat.c"]
    patched["mcat.c"] = patched["mcat.c"].replace(marker, marker + block)
    result = verify(load_target("t11"), patched, crash, 8)
    assert result["checks"]["crash_gone"] and result["checks"]["benign_identical"]
    assert not (result["checks"]["fuzz_clean"] and result["checks"]["variants_clean"])
    assert result["verdict"] == REJECTED
    assert any("incomplete" in flag for flag in result["flags"])


@on_mac
def test_a_patch_that_does_not_compile_is_rejected(crash: bytes) -> None:
    patched = source("t11")
    patched["mcat.c"] += "\nthis is not C\n"
    result = verify(load_target("t11"), patched, crash, 3)
    assert result["verdict"] == REJECTED and result["flags"] == ["the patched source does not build"]


@on_mac
def test_a_patch_for_one_bug_is_not_blamed_for_the_other_bug_of_the_program(monkeypatch: pytest.MonkeyPatch) -> None:
    """t17 has two planted bugs. This patch is the reference fix for the first one only.

    The only variant is the crash file of the second bug, so nothing depends on what a fuzz pass reaches.
    """
    target = load_target("t17")
    patched = {**source("t17"), "metrics.c": source("t21")["metrics.c"]}
    crash, second = ((ROOT / "bench" / "crashes" / "t17" / f"bug{n}.bin").read_bytes() for n in (1, 2))
    monkeypatch.setattr("crashproof.verify.mutate", lambda data: [second])
    other = frozenset({"heap-buffer-overflow in print_pair < print_tables < fnt_dump"})
    alone = verify(target, patched, crash, 1)
    assert alone["verdict"] == REJECTED and "print_pair" in " ".join(alone["crashes_left"])
    told = verify(target, patched, crash, 1, other)
    assert told["verdict"] == MACHINE_CHECKED and told["crashes_left"] == []
    assert any("not fixed by this patch" in flag and "print_pair" in flag for flag in told["flags"])
    nothing_fixed = verify(target, source("t17"), crash, 1, other)
    assert nothing_fixed["verdict"] == REJECTED and not nothing_fixed["checks"]["crash_gone"]
