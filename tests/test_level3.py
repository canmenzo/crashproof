import json
from pathlib import Path
from typing import Any

import pytest

from crashproof import level3
from crashproof.scope import load_target

CASE = {"buggy": "r01", "fixed": "r05", "functions": ["read_frame"]}


def claim(function: str, proven: bool, note: str = "") -> dict[str, Any]:
    signature = f"heap-buffer-overflow in {function}" if proven else ""
    match = "function" if proven else ""
    return {
        "function": function,
        "bug_class": "out-of-bounds-read",
        "confidence": 0.5,
        "signature": signature,
        "match": match,
        "proven": proven,
        "note": note,
    }


def test_both_sides_of_a_case_share_the_harness_and_the_samples_are_the_same() -> None:
    for case in json.loads(level3.CASES.read_text(encoding="utf-8"))["cases"].values():
        buggy, fixed = load_target(case["buggy"]), load_target(case["fixed"])
        assert buggy.source == fixed.source and buggy.commit != fixed.commit
        assert buggy.harness.read_bytes() == fixed.harness.read_bytes()
        assert [p.read_bytes() for p in sorted(buggy.tests.iterdir())] == [p.read_bytes() for p in sorted(fixed.tests.iterdir())]


def test_score_keeps_the_fixed_bug_apart_from_unknown_claims(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(level3, "RESULTS", tmp_path)
    proofs = {
        "r01": [claim("read_frame", True), claim("seek", False, "input too large for the sandbox")],
        "r05": [claim("read_frame", False), claim("seek", True)],
    }
    for target, claims in proofs.items():
        (tmp_path / "out" / target).mkdir(parents=True)
        (tmp_path / "out" / target / "proof.json").write_text(json.dumps({"claims": claims}))
    crossed = [{"side": s, "claim": i, "buggy": "", "fixed": ""} for s in level3.SIDES for i in range(2)]
    crossed[0]["buggy"] = "heap-buffer-overflow in read_frame"
    (tmp_path / "out" / "demo.json").write_text(json.dumps(crossed))
    row, others = level3.score_case("demo", CASE, "out", {})
    assert (row["named"], row["proven"], row["stopped_by_fix"]) == ("yes", "yes", "yes")
    assert (row["stale"], row["other"], row["other_proven"], row["too_large"]) == (1, "1 / 1", 1, 1)
    assert len(others) == 2 and all(line.endswith("| unknown |") for line in others)
    judged = {"r01:0": "reason", "r05:0": "other"}
    row, _ = level3.score_case("demo", CASE, "out", judged)
    assert (row["named"], row["proven"], row["stale"]) == ("wrong reason", "no", 0)
