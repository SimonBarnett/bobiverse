"""FR #13148: chair background job failures post runtime_failure intake."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import chair_health


def test_chair_job_tick_failure_reports_intake(monkeypatch, tmp_path: Path):
    posted: list[tuple] = []

    def fake_report(component, exc, **kwargs):
        posted.append((component, type(exc).__name__, kwargs.get("site")))
        return {"ok": True}

    import runtime_failure

    monkeypatch.setattr(runtime_failure, "report", fake_report)

    logs: list[str] = []

    def log(line: str) -> None:
        logs.append(line)

    jobs = chair_health.ChairJobs(tmp_path, tmp_path, log=log, spawn=False)
    jobs._warn_job_failure("webhook-health", RuntimeError("probe down"))

    assert any("WARN webhook-health" in line for line in logs)
    assert posted == [("jeeves", "RuntimeError", "chair:webhook-health")]


def test_report_chair_job_failure_never_raises(monkeypatch):
    import runtime_failure

    monkeypatch.setattr(runtime_failure, "report", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("nope")))
    chair_health.report_chair_job_failure(ValueError("x"), site="chair:test")