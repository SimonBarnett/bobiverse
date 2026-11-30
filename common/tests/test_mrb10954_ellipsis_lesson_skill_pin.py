"""MRB #10954: pin harvest lesson for FR #10763 second ellipsis gate paths."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
TIP = "<!-- harvest-tip:intake-in_0737052bc8d04896 -->"
NEEDLE = (
    "When MRB adds a second Lessons:-bullet ellipsis case, wire both empty skill-source "
    "(~3515) and multi-lesson Lessons: (~3231) paths in intake.py."
)
BAD = "empty-file (~3490) and multi-lesson (~3212)"


def test_mrb10954_single_harvest_tip_anchor():
    text = HARVEST.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert text.count(TIP) == 1
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert TIP in text
    assert text.index(TIP) < eof
    assert NEEDLE in text
    start = text.index(TIP)
    window = text[start : text.index(NEEDLE) + len(NEEDLE)]
    assert NEEDLE in window
    assert BAD not in window