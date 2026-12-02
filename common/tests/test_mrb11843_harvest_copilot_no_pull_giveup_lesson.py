"""MRB #11843: pin Copilot ear no-pull_ref GIVEUP harvest tip (intake in_cd251b306a634fb0)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

ANCHOR = "<!-- harvest-tip:intake-in_cd251b306a634fb0 -->"
NEEDLE = (
    "Copilot ear seat: completed FR without pull_ref must GIVEUP reason=no-pull-url "
    "not DONE with issue URL"
)


def test_mrb11843_copilot_no_pull_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(ANCHOR) == 1, ANCHOR
    start = text.index(ANCHOR)
    assert start < eof, ANCHOR
    window = text[start : start + max(400, len(NEEDLE) + 64)]
    assert NEEDLE in window, (ANCHOR, NEEDLE)