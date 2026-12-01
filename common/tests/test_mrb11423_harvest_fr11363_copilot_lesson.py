"""MRB #11423: pin FR #11363 ear !copilot harvest lesson (intake in_ens_2b926fd464aa)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

ANCHOR = "<!-- harvest-tip:intake-in_ens_2b926fd464aa -->"
NEEDLE = (
    "FR #11363: mirror !seats pattern---bob_copilot.decide in ear handler, "
    "sync_chair_copilot_flag for chair handoff gating"
)


def test_mrb11423_fr11363_copilot_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(ANCHOR) == 1
    start = text.index(ANCHOR)
    assert start < eof
    assert NEEDLE in text[start : start + 400]