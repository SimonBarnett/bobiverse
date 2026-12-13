# -*- coding: utf-8 -*-
"""MRB #14549 hostile: monitoring.md idle_seats FR #14404 docs follow PR #14407."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MONITORING = ROOT / "jeeves" / "docs" / "monitoring.md"


def test_mrb14549_monitoring_idle_seats_fr14404_overlay_docs():
    text = MONITORING.read_text(encoding="utf-8")
    assert "Intervene chair outbox (FR #14404):" in text
    assert "intervene_from_report" in text
    assert "live_report_non_chair_overlay" in text
    assert "local_idle_absent_on_live" in text
    assert "filter_closed_assign_rows" in text
    idx = text.index("FR #14338 / #14404 (non-chair overlay live authority)")
    window = text[idx : idx + 2000]
    assert "BOB_CHAIR_OUTBOX" in window