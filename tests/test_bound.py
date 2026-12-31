"""The CBMC outputs in tests/reports are real, captured from the tiny demo below."""

import sys
from pathlib import Path
from typing import Any

import pytest

from crashproof.bound import NOT_DECIDED, PROVED, REFUTED, check_harness, decide, macros, number, read_cbmc
from crashproof.scope import Target

on_mac = pytest.mark.skipif(sys.platform != "darwin", reason="CBMC runs on macOS here")
REPORTS = Path(__file__).parent / "reports"

BAD = """#include <stddef.h>
#include <stdint.h>

int demo_scale(int total);

int demo_sum(const uint8_t *data, size_t len)
{
    uint8_t table[8];
    int total = 0;
    size_t i;

    for (i = 0; i < len; i++) {
        table[i] = data[i];
        total += table[i];
    }
    return demo_scale(total);
}
"""
GOOD = BAD.replace("    for (i = 0;", "    if (len > sizeof(table))\n        return -1;\n    for (i = 0;")
HARNESS = """#include <stddef.h>
#include <stdint.h>

#define PROOF_BYTES 9
#define PROOF_UNWIND 11

int demo_sum(const uint8_t *data, size_t len);

void proof(void)
{
    uint8_t data[PROOF_BYTES];
    size_t len;

    __CPROVER_assume(len <= PROOF_BYTES);
    demo_sum(data, len);
}
"""


def captured(name: str) -> dict[str, Any]:
    output = (REPORTS / f"cbmc-{name}.txt").read_text(encoding="utf-8")
    return read_cbmc({"exit": 10, "killed": "", "output": output, "log": ""})


def test_a_violation_is_read_with_its_function_and_a_short_counterexample() -> None:
    result = captured("violation")
    assert result["status"] == "violation" and result["functions"] == ["demo_sum"]
    assert result["violations"] == ["demo_sum.array_bounds.1: line 13 array 'table' upper bound in table[(signed long int)i]"]
    assert "len=9ul" in result["trace"] and "Violated property" in result["trace"]
    assert len(result["trace"].splitlines()) <= 31


def test_a_function_without_a_body_is_an_assumption_not_a_violation() -> None:
    result = captured("pass")
    assert result["status"] == "pass" and result["violations"] == [] and result["no_body"] == ["demo_scale"]


def test_a_loop_bound_that_is_too_small_is_not_a_pass() -> None:
    result = captured("unwind")
    assert result["status"] == "unwinding" and "loop bound is too small" in result["why"]


def test_a_stopped_or_broken_run_decides_nothing() -> None:
    assert read_cbmc({"exit": -9, "killed": "timeout", "output": "", "log": ""})["status"] == "stopped"
    assert read_cbmc({"exit": 6, "killed": "", "output": "", "log": "PARSING ERROR"})["status"] == "error"


def test_decide() -> None:
    violation, passing, unwinding = captured("violation"), captured("pass"), captured("unwind")
    assert decide(violation, passing, ["demo_sum"])[0] == PROVED
    assert decide(violation, violation, ["demo_sum"])[0] == REFUTED
    assert decide(violation, unwinding, ["demo_sum"])[0] == NOT_DECIDED
    outcome, reason = decide(passing, passing, ["demo_sum"])
    assert outcome == NOT_DECIDED and "proves nothing" in reason, "a harness that passes on the buggy code is worthless"
    outcome, reason = decide(violation, passing, ["another_function"])
    assert outcome == NOT_DECIDED and "not where the sanitizer crashed" in reason


def test_number_reads_the_declared_bounds() -> None:
    assert number(HARNESS, "PROOF_BYTES") == 9 and number(HARNESS, "PROOF_UNWIND") == 11
    assert number("#define PROOF_BYTES (8) /* open bytes */\n", "PROOF_BYTES") == 8
    assert number("int x;\n", "PROOF_BYTES") == 0 and number("#define PROOF_BYTESX 8\n", "PROOF_BYTES") == 0


def test_a_harness_may_not_swap_out_the_code_under_test(demo: Target) -> None:
    swapped = "#define malloc proof_malloc\n#  undef free\n" + HARNESS
    assert macros(HARNESS) == [] and macros(swapped) == ["malloc", "free"]
    result = check_harness(demo, {"demo.c": GOOD}, swapped, ["demo_sum"])
    assert result["outcome"] == NOT_DECIDED and "malloc, free" in result["reason"]


@pytest.fixture
def demo(tmp_path: Path) -> Target:
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "demo.c").write_text(BAD)
    return Target(name="demo", dir=tmp_path, kind="training", source="test", license="test")


@on_mac
def test_a_real_fix_is_proved_and_the_assumptions_are_listed(demo: Target) -> None:
    result = check_harness(demo, {"demo.c": GOOD}, HARNESS, ["demo_sum"])
    assert result["outcome"] == PROVED and result["bytes"] == 9
    assert result["assumptions"][0] == "__CPROVER_assume(len <= PROOF_BYTES);"
    assert "demo_scale" in result["assumptions"][1]


@on_mac
def test_a_patch_that_changes_nothing_is_refuted_with_a_counterexample(demo: Target) -> None:
    result = check_harness(demo, {"demo.c": BAD}, HARNESS, ["demo_sum"])
    assert result["outcome"] == REFUTED and "Violated property" in result["counterexample"]


@on_mac
def test_a_harness_that_assumes_the_bug_away_proves_nothing(demo: Target) -> None:
    tame = HARNESS.replace("len <= PROOF_BYTES", "len <= 8")
    result = check_harness(demo, {"demo.c": GOOD}, tame, ["demo_sum"])
    assert result["outcome"] == NOT_DECIDED and "proves nothing" in result["reason"]


@on_mac
def test_a_loop_bound_below_the_input_size_decides_nothing(demo: Target) -> None:
    result = check_harness(demo, {"demo.c": GOOD}, HARNESS.replace("PROOF_UNWIND 11", "PROOF_UNWIND 4"), ["demo_sum"])
    assert result["outcome"] == NOT_DECIDED
