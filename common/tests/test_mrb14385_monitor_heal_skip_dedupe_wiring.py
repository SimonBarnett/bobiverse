"""MRB #14385: hostile pin FR #14142 heal path stays wired in intake dedupe branch."""
from __future__ import annotations

from pathlib import Path


def test_mrb14385_skip_closed_monitor_before_apply_dedupe_match():
    intake_py = Path(__file__).resolve().parents[1] / "scripts" / "intake.py"
    text = intake_py.read_text(encoding="utf-8")
    assert "def _skip_closed_monitor_idle_dedupe_hit" in text
    assert 'rec["action"] = "filed_after_heal"' in text
    anchor = text.index("hit = _lookup_dedupe_hit(home, filer, repo, dkey)")
    window = text[anchor : anchor + 400]
    assert "_skip_closed_monitor_idle_dedupe_hit" in window
    assert "if hit:" in window