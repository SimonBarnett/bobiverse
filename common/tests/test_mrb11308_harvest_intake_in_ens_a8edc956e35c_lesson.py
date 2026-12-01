"""MRB #11308: open FR PR already Closes harvest tip before eof."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

ANCHOR = "<!-- harvest-tip:intake-in_ens_a8edc956e35c -->"
NEEDLE = (
    "When an open FR PR already Closes the issue with tests and evidence, "
    "verify and DONE with that URL --- do not re-implement on re-offer"
)


def test_mrb11308_intake_lesson_single_anchor_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(ANCHOR) == 1
    start = text.index(ANCHOR)
    assert start < eof
    assert NEEDLE in text[start : start + 400]