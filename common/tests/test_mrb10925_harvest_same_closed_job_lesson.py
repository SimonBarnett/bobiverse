"""MRB #10925: pin harvest lesson for cloud ear same_closed_job on full assign (FR #10682)."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"
ANCHOR = "harvest-tip:intake-in_f7d3a371fa694f31"
LESSON = (
    "After DONE|GIVEUP, apply same_closed_job to full assign lines, "
    "not only NAK busy restarts"
)


def test_mrb10925_harvest_same_closed_job_lesson_contiguous():
    text = SKILL.read_text(encoding="utf-8")
    assert ANCHOR in text
    anchor = text.index(ANCHOR)
    window = text[anchor : anchor + 400]
    assert LESSON in window
    eof = text.index("<!-- harvest-lessons-eof -->", anchor)
    assert anchor < eof