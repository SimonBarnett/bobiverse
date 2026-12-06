"""FR #13148: bobcallback authenticated handler failures use runtime_failure intake."""
from __future__ import annotations

from pathlib import Path

import bobcallback


def test_bobcallback_handler_failure_reports_runtime_failure(monkeypatch, tmp_path: Path):
    posted: list[tuple] = []

    def fake_report_message(component, message, **kwargs):
        posted.append((component, message, kwargs.get("site")))
        return {"ok": True}

    import runtime_failure

    monkeypatch.setattr(runtime_failure, "report_message", fake_report_message)
    announces: list[str] = []
    monkeypatch.setattr(bobcallback, "_announce", lambda home, msg: announces.append(msg))

    bobcallback._try_report_handler_failure(tmp_path, None, route="report", err="boom")

    assert any("WEBHOOK fail" in a for a in announces)
    assert posted == [("jeeves", "route=report err=boom", "bobcallback:report")]