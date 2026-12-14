"""MRB #14654: pin scoped vision/skill FR harvest lesson before harvest-lessons-eof."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-troubleshooting" / "SKILL.md"

ANCHOR = "<!-- harvest-tip:intake-in_f747d33a98d34f7a -->"
NEEDLE = (
    "Scoped vision/skill FRs: pytest pinning Watch-BobTray labels catches doc drift; "
    "stale bob-tray-dialogs is follow-up intake not FAIL"
)


def test_mrb14654_scoped_vision_lesson_contiguous_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(ANCHOR) == 1
    start = text.index(ANCHOR)
    assert start < eof
    window = text[start:eof]
    assert NEEDLE in window
    assert "pytest pinning Watch-BobTray labels" in window