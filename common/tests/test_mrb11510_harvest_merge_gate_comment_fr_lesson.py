"""MRB #11510: pin mrb_merge_gate FR# mention scan lesson (intake in_ens_43cb1e89f827)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

TIP = "<!-- harvest-tip:intake-in_ens_43cb1e89f827 -->"
NEEDLE = (
    "mrb_merge_gate scans every PR comment for FR#issue mentions"
    " --- prior seat boards citing held siblings block merge until hold clears"
)


def test_mrb11510_merge_gate_comment_fr_scan_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(TIP) == 1
    assert text.count(NEEDLE) == 1
    start = text.index(TIP)
    assert start < eof
    window = text[start : start + max(400, len(NEEDLE) + 64)]
    assert NEEDLE in window