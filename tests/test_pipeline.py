from pathlib import Path
from typing import Any

import pytest

from crashproof import pipeline
from crashproof.pipeline import Config, load_config, run_pass
from crashproof.scope import load_target
from crashproof.verify import MACHINE_CHECKED, REJECTED


def test_config_file_loads() -> None:
    cfg = load_config()
    assert cfg.scan_model == "sonnet" and cfg.patch_model == "opus"
    assert cfg.model_calls_per_day > 0 and cfg.wall_minutes_per_day > 0


def test_a_stopped_pass_resumes_without_repeating_finished_stages(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []

    def fake_scan(*args: Any) -> dict[str, Any]:
        calls.append("scan")
        return {"claims": []}

    def failing_prove(*args: Any) -> dict[str, Any]:
        calls.append("prove")
        raise ConnectionError("ssh dropped")

    def fake_prove(*args: Any) -> dict[str, Any]:
        calls.append("prove")
        return {"claims": [], "findings": []}

    target = load_target("t01")
    monkeypatch.setattr(pipeline, "scan", fake_scan)
    monkeypatch.setattr(pipeline, "prove", failing_prove)
    with pytest.raises(ConnectionError):
        run_pass(target, tmp_path, Config())
    monkeypatch.setattr(pipeline, "prove", fake_prove)
    done = run_pass(target, tmp_path, Config())
    assert calls == ["scan", "prove", "prove"], "the scan was not paid for twice"
    assert done["target"] == "t01" and (tmp_path / "done.json").exists()


def test_the_bound_stage_runs_only_for_a_machine_checked_patch(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    finding: dict[str, Any] = {"claim": None, "input_hex": "00", "signature": "heap-buffer-overflow in f", "frames": []}
    verdicts = iter([REJECTED, MACHINE_CHECKED])
    bound_calls: list[int] = []

    def fake_bound(*args: Any) -> dict[str, Any]:
        bound_calls.append(1)
        return {"outcome": "not decided"}

    monkeypatch.setattr(pipeline, "scan", lambda *a: {"claims": []})
    monkeypatch.setattr(pipeline, "prove", lambda *a: {"claims": [], "findings": [finding, finding]})
    monkeypatch.setattr(pipeline, "patch", lambda *a: {"diff": "-a\n+b", "files": {}, "seconds": 0})
    monkeypatch.setattr(pipeline, "verify", lambda *a: {"verdict": next(verdicts), "flags": [], "checks": {}})
    monkeypatch.setattr(pipeline, "report", lambda *a: "draft")
    monkeypatch.setattr(pipeline, "bound", fake_bound)
    run_pass(load_target("t01"), tmp_path, Config())
    assert bound_calls == [1]
    assert not (tmp_path / "bound-0.json").exists() and (tmp_path / "bound-1.json").exists()
