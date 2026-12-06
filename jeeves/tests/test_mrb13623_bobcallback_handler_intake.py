"""MRB #13623 hostile: bobcallback auth handler failures use runtime_failure (FR #13148)."""
from __future__ import annotations

from pathlib import Path

import bobcallback


def test_mrb13623_bobcallback_handler_failure_uses_report_message(monkeypatch, tmp_path: Path):
    posted: list[tuple] = []

    def fake_report_message(component, message, **kwargs):
        posted.append((component, message, kwargs.get("site")))

    import runtime_failure

    monkeypatch.setattr(runtime_failure, "report_message", fake_report_message)
    monkeypatch.setattr(bobcallback, "_announce", lambda *a, **k: None)

    bobcallback._try_report_handler_failure(tmp_path, None, route="report", err="probe fail")
    assert len(posted) == 1
    assert posted[0][0] == "jeeves"
    assert posted[0][2] == "bobcallback:report"
    assert "route=report" in posted[0][1]