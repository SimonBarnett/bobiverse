"""MRB #11537: pin ci_offer_gate harvest lesson (intake in_f12932800b9249de)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

TIP = "<!-- harvest-tip:intake-in_f12932800b9249de -->"
NEEDLE = (
    "Block FR/MRB and ungated offerable_count while catalog workflow_run is in_progress"
)


def test_mrb11537_ci_offer_gate_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(TIP) == 1
    start = text.index(TIP)
    assert start < eof
    window = text[start : start + max(280, len(NEEDLE) + 80)]
    assert NEEDLE in window
    assert "gitjobs.Ci linked to Build" in window