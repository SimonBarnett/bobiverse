"""MRB #14540: pin FR #9557 docs cross-reference to FR #14404 overlay path."""
from __future__ import annotations

from repo_layout import ROOT

MONITOR = ROOT / "jeeves/docs/monitoring.md"


def test_mrb14540_monitoring_9557_crossrefs_non_chair_overlay():
    text = MONITOR.read_text(encoding="utf-8")
    assert "non-chair overlay path below (FR #14404)" in text
    assert "source=live_report_non_chair_overlay" in text
    raw = MONITOR.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    assert raw.endswith(b"\n")