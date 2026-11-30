"""MRB #10928 pin: harvest fold lesson for FR #10685 / #10670 fixtures."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"
TIP_10928 = "<!-- harvest-tip:intake-in_2dc9ed31bcb94967 -->"
NEEDLE_10928 = (
    "After merging main into an open startworker seats-off PR, re-run test_fr10685 "
    "and test_fr10670---empty-online suppress fixtures must set explicit bridge "
    "seat_target>0 when env pin is absent."
)
TIP_F7 = "<!-- harvest-tip:intake-in_f7d3a371fa694f31 -->"
NEEDLE_F7 = (
    "After DONE|GIVEUP, apply same_closed_job to full assign lines, "
    "not only NAK busy restarts"
)


def test_mrb10928_startworker_fold_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    for tip, needle in (
        (TIP_10928, NEEDLE_10928),
        (TIP_F7, NEEDLE_F7),
    ):
        assert tip in text
        assert needle in text
        assert text.index(tip) < eof
        assert text.index(needle) < eof
        assert needle in text[text.index(tip) : text.index(needle) + len(needle)]