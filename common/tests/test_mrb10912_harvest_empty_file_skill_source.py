"""MRB #10912: pin harvest lesson for empty-file skill-source MRB (FR #8642 / #10717)."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"
ANCHOR = "harvest-tip:intake-in_143596011395457f"
LESSON = (
    "Empty-file harvest skill-source tips: test Lessons bullets and lesson: footer "
    "before legacy what/where collapse."
)


def test_mrb10912_harvest_skill_empty_file_lesson_contiguous():
    text = SKILL.read_text(encoding="utf-8")
    assert ANCHOR in text
    anchor = text.index(ANCHOR)
    window = text[anchor : anchor + 400]
    assert LESSON in window