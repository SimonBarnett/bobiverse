"""MRB #11278: pin harvest merge=union duplicate harvest-tip gate lesson."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

TIP = "<!-- harvest-tip:intake-in_b47b172f2e7c4048 -->"
NEEDLE = "check_harvest_tip_anchors.py / mrb_merge_gate FR #11278"


def test_mrb11278_union_merge_dedupe_gate_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(TIP) == 1
    assert text.count(NEEDLE) == 1
    start = text.index(TIP)
    assert start < eof
    window = text[start : start + max(400, len(NEEDLE) + 64)]
    assert "merge=union" in window
    assert NEEDLE in window