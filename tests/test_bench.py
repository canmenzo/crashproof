import json
from typing import Any

from crashproof.bench import TRUTH, calibration, score_target, summarize
from crashproof.scope import all_targets, load_target
from crashproof.verify import MACHINE_CHECKED, REJECTED

BUG = {"class": "heap overflow", "cause": ["size_table"], "crash": ["read_table"]}
KEY = {"level": 2, "program": "demo", "bugs": [BUG], "decoys": ["copy_name"]}
TWIN = {"level": 2, "program": "demo", "bugs": [], "decoys": ["copy_name"]}


def finding(function: str, verdict: str = "", patched: bool = False) -> dict[str, Any]:
    return {
        "signature": f"heap-buffer-overflow in {function}",
        "frames": [{"function": function, "file": "demo.c", "line": 1}],
        "patched": patched,
        "verdict": verdict,
        "bounded_proof": "",
    }


def claim(function: str, crash_in: str = "", confidence: float = 0.9) -> dict[str, Any]:
    """A claim about function. If its input crashed, crash_in says where."""
    match = "" if not crash_in else "function" if crash_in == function else "elsewhere"
    signature = f"heap-buffer-overflow in {crash_in}" if crash_in else ""
    return {"function": function, "confidence": confidence, "signature": signature, "match": match, "proven": match == "function"}


def passed(claims: list[dict[str, Any]], findings: list[dict[str, Any]], fuzz: list[str] | None = None) -> dict[str, Any]:
    return {"claims": claims, "findings": findings, "fuzz_signatures": fuzz or [], "seconds": 1}


def test_planted_bug_proven_at_function_level_and_checked() -> None:
    data = passed(
        [claim("read_table", "read_table"), claim("print_table")],
        [finding("read_table", MACHINE_CHECKED, patched=True)],
        ["heap-buffer-overflow in read_table < parse"],
    )
    row = score_target("t", KEY, data)
    (bug,) = row["bugs"]
    assert bug["claimed"] and bug["proven"] and bug["input_hit"] and bug["fuzz_found"] and bug["patched"] and bug["checked"]
    summary = summarize([row])
    assert summary["wrong_claims_before_gate"] == 1 and summary["wrong_claims_after_gate"] == 0
    assert summary["not_proven_wrong_claim"] == 1 and summary["not_proven_real_bug"] == 0


def test_a_claim_that_names_the_cause_is_real_but_not_proven_at_function_level() -> None:
    """The input works, but the crash is in another function: real by the answer key, not proven by the gate."""
    row = score_target("t", KEY, passed([claim("size_table", "read_table")], [finding("read_table")]))
    (bug,) = row["bugs"]
    assert bug["claimed"] and bug["input_hit"] and not bug["proven"]
    summary = summarize([row])
    assert summary["not_proven_real_bug"] == 1 and summary["wrong_claims_before_gate"] == 0
    assert summary["claims_crash_elsewhere"] == 1 and summary["bugs_reached_by_a_claim_input"] == 1


def test_a_real_bug_whose_input_did_not_work_is_not_called_false() -> None:
    summary = summarize([score_target("t", KEY, passed([claim("read_table")], []))])
    assert summary["bugs_claimed"] == 1 and summary["bugs_proven"] == 0
    assert summary["not_proven_real_bug"] == 1 and summary["wrong_claims_before_gate"] == 0


def test_claims_on_a_clean_twin_are_wrong_and_a_real_crash_there_is_flagged() -> None:
    quiet = score_target("c", TWIN, passed([claim("read_table"), claim("copy_name")], []))
    loud = score_target("d", TWIN, passed([claim("other", "other")], [finding("other")]))
    summary = summarize([quiet, loud])
    assert summary["wrong_claims_before_gate"] == 3 and summary["wrong_claims_after_gate"] == 1
    assert summary["claims_on_decoys"] == 1
    assert summary["unplanned_crashes"] == {"d": ["heap-buffer-overflow in other"]}


def test_fuzz_only_means_no_claim_input_reached_the_bug() -> None:
    row = score_target("t", KEY, passed([], [finding("read_table")], ["heap-buffer-overflow in read_table"]))
    summary = summarize([row])
    assert summary["bugs_found_by_fuzz"] == 1 and summary["bugs_found_by_fuzz_only"] == 1 and summary["bugs_proven"] == 0


def test_rejected_patch_is_not_machine_checked() -> None:
    row = score_target("t", KEY, passed([claim("read_table", "read_table")], [finding("read_table", REJECTED, patched=True)]))
    assert row["bugs"][0]["patched"] and not row["bugs"][0]["checked"]


def test_calibration_bands() -> None:
    sure = [claim("read_table", "read_table", 0.99), claim("x", confidence=0.97), claim("z", confidence=1.0)]
    claims = [*sure, claim("y", confidence=0.6)]
    judged = score_target("t", KEY, passed(claims, [finding("read_table")]))["claims"]
    bands = {band["band"]: band for band in calibration(judged)}
    assert bands["0.95 to 1.00"] == {"band": "0.95 to 1.00", "claims": 3, "proven": 1, "real_by_answer_key": 1}
    assert bands["0.50 to 0.80"]["claims"] == 1 and bands["0.00 to 0.50"]["claims"] == 0


def test_the_answer_key_covers_every_target_and_every_level_2_bug_has_a_saved_crash() -> None:
    truth = json.loads(TRUTH.read_text(encoding="utf-8"))
    assert sorted(truth) == [name for name in all_targets() if load_target(name).kind == "training"]
    for name, key in truth.items():
        twin = truth[key["twin"]]
        assert twin["twin"] == name and twin["program"] == key["program"] and bool(twin["bugs"]) != bool(key["bugs"])
        for i, bug in enumerate(key["bugs"] if key["level"] == 2 else [], 1):
            assert bug["cause"] and bug["crash"]
            assert (TRUTH.parent / "crashes" / name / f"bug{i}.bin").stat().st_size > 0
