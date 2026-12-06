"""FR #13148: bobcallback handler failures route through runtime_failure (MRB pin)."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import bobcallback


def test_bobcallback_handler_failure_uses_report_message(monkeypatch, tmp_path: Path):
    posted: list[tuple] = []

    def fake_report_message(component, message, **kwargs):
        posted.append((component, message[:40], kwargs.get("site")))
        return {"ok": True}

    import runtime_failure

    monkeypatch.setattr(runtime_failure, "report_message", fake_report_message)
    monkeypatch.setattr(bobcallback, "_announce", lambda *_a, **_k: None)

    bobcallback._try_report_handler_failure(
        tmp_path,
        None,
        route="intake",
        err="socket closed",
    )
    assert posted == [("jeeves", "route=intake err=socket closed", "bobcallback:intake")]


def test_bobcallback_failure_skips_raw_intake_process(monkeypatch, tmp_path: Path):
    import runtime_failure

    monkeypatch.setattr(
        runtime_failure,
        "report_message",
        lambda *a, **k: {"ok": True},
    )
    monkeypatch.setattr(bobcallback, "_announce", lambda *_a, **_k: None)

    def boom(*_a, **_k):
        raise AssertionError("process_intake must not run for webhook handler failures")

    import intake

    monkeypatch.setattr(intake, "process_intake", boom)
    bobcallback._try_report_handler_failure(tmp_path, object(), route="x", err="y")