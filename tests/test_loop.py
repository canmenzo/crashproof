import json
import time
from pathlib import Path
from typing import Any

import pytest

from crashproof import ledger, loop
from crashproof.model import ModelUnavailable
from crashproof.pipeline import Config
from crashproof.scope import Target


@pytest.fixture(autouse=True)
def sandbox(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point the ledger, the results folder and the STOP file at a temp folder."""
    monkeypatch.setattr(ledger, "RESULTS", tmp_path)
    monkeypatch.setattr(loop, "RESULTS", tmp_path)
    monkeypatch.setattr(loop, "STOP", tmp_path / "STOP")
    return tmp_path


def test_check_passes_inside_the_budget() -> None:
    ledger.log("model", seconds=5)
    loop.check(Config(model_calls_per_day=2))


def test_model_call_cap_stops_the_loop() -> None:
    ledger.log("model", seconds=5)
    ledger.log("model", seconds=5)
    with pytest.raises(loop.OverBudget):
        loop.check(Config(model_calls_per_day=2))


def test_wall_time_cap_counts_model_and_mac_seconds() -> None:
    ledger.log("model", seconds=40)
    ledger.log("mac", seconds=30)
    with pytest.raises(loop.OverBudget):
        loop.check(Config(wall_minutes_per_day=1))


def test_yesterdays_calls_do_not_count(sandbox: Path) -> None:
    old = {"day": "2000-01-01", "time": "00:00:00", "kind": "model", "seconds": 99999}
    (sandbox / "ledger.jsonl").write_text(json.dumps(old) + "\n")
    loop.check(Config(model_calls_per_day=1, wall_minutes_per_day=1))


def test_stop_file_stops_before_anything_else(sandbox: Path) -> None:
    (sandbox / "STOP").write_text("")
    with pytest.raises(loop.Stopped):
        loop.check(Config())


def test_only_one_run_holds_the_lock(sandbox: Path) -> None:
    first = loop.hold_lock(sandbox / "run.lock")
    with pytest.raises(SystemExit, match="another crashproof run"):
        loop.hold_lock(sandbox / "run.lock")
    first.close()
    loop.hold_lock(sandbox / "run.lock").close()


def test_next_pass_rotates_and_resumes(tmp_path: Path) -> None:
    root = tmp_path / "passes"
    assert loop.next_pass(["a", "b"], root) == ("a", root / "a" / "0001")
    (root / "a" / "0001").mkdir(parents=True)
    assert loop.next_pass(["a", "b"], root) == ("a", root / "a" / "0001"), "unfinished pass first"
    (root / "a" / "0001" / "done.json").write_text("{}")
    assert loop.next_pass(["a", "b"], root) == ("b", root / "b" / "0001")
    (root / "b" / "0001").mkdir(parents=True)
    (root / "b" / "0001" / "done.json").write_text("{}")
    assert loop.next_pass(["a", "b"], root) == ("a", root / "a" / "0002")


def fake_target(name: str) -> Target:
    return Target(name=name, dir=Path(name), kind="training", source="test", license="test")


def test_run_stops_at_the_cap_and_then_at_the_stop_file(sandbox: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    waits: list[float] = []

    def fake_pass(target: Target, out: Path, cfg: Config, before: Any) -> dict[str, Any]:
        before("claims")
        ledger.log("model", seconds=1)
        out.mkdir(parents=True)
        (out / "done.json").write_text("{}")
        return {}

    def fake_wait(seconds: float) -> None:
        waits.append(seconds)
        (sandbox / "STOP").write_text("")

    monkeypatch.setattr(loop, "run_pass", fake_pass)
    monkeypatch.setattr(loop, "load_target", fake_target)
    monkeypatch.setattr(loop, "wait", fake_wait)
    loop.run(Config(model_calls_per_day=3, targets=("a", "b")))

    assert ledger.today()[0] == 3, "exactly the cap, not one call more"
    assert len(waits) == 1 and waits[0] > 0, "over budget means one long wait, until midnight"
    status = json.loads((sandbox / "status.json").read_text())
    assert status["state"] == "stopped by STOP file"
    assert status["totals"]["passes"] == 3


def test_run_backs_off_longer_each_time_the_model_is_unavailable(sandbox: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    waits: list[float] = []

    def fake_pass(target: Target, out: Path, cfg: Config, before: Any) -> dict[str, Any]:
        raise ModelUnavailable("usage limit reached")

    def fake_wait(seconds: float) -> None:
        waits.append(seconds)
        if len(waits) == 3:
            (sandbox / "STOP").write_text("")

    monkeypatch.setattr(loop, "run_pass", fake_pass)
    monkeypatch.setattr(loop, "load_target", fake_target)
    monkeypatch.setattr(loop, "wait", fake_wait)
    loop.run(Config(targets=("a",)))
    assert waits == [60, 120, 240]


def test_wait_ends_early_when_stop_appears(sandbox: Path) -> None:
    (sandbox / "STOP").write_text("")
    start = time.monotonic()
    loop.wait(60)
    assert time.monotonic() - start < 1
