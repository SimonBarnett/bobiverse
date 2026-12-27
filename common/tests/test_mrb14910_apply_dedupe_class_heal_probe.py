"""MRB #14910: hostile pin closed heal path uses per-class probe helper."""

from __future__ import annotations

from pathlib import Path


def test_mrb14910_apply_dedupe_closed_branch_calls_class_heal_probe():
    intake_py = Path(__file__).resolve().parents[1] / "scripts" / "intake.py"
    text = intake_py.read_text(encoding="utf-8")
    start = text.index("def _apply_dedupe_match")
    end = text.index("\ndef ", start + 1)
    body = text[start:end]
    assert "if state == \"closed\":" in body
    assert "monitor_heal_receipt_incident_still_active_for_intake(title_s_probe)" in body
    closed_idx = body.index("if state == \"closed\":")
    closed_tail = body[closed_idx : closed_idx + 600]
    assert "monitor_idle_open_work_starve_still_active_for_intake" not in closed_tail