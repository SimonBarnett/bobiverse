"""MRB #11041 pin: FR #10998 offer stamp lesson contiguous in harvest SKILL."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"
TIP = "<!-- harvest-tip:intake-in_1b6d327d31054e4b -->"
NEEDLE = (
    "offer_focus_top default checkers are None; "
    "depends_issue_open_checker is heal/sweep only"
)


def test_mrb11041_offer_stamp_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(NEEDLE) == 1
    assert TIP in text
    assert text.index(TIP) < eof
    assert text.index(NEEDLE) < eof
    assert NEEDLE in text[text.index(TIP) : text.index(TIP) + 280]