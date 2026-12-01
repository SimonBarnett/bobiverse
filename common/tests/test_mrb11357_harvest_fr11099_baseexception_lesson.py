"""MRB #11357: FR #11099 harvest tip — BaseException on hash-mismatch crash_report."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

ANCHOR = "<!-- harvest-tip:intake-in_fe5ba7e7afab4a6c -->"
NEEDLE = (
    "FR #11099 follow-up: crash_report on hash mismatch must except BaseException "
    "(KeyboardInterrupt is not Exception)"
)


def test_mrb11357_intake_lesson_single_anchor_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(ANCHOR) == 1
    start = text.index(ANCHOR)
    assert start < eof
    assert NEEDLE in text[start : start + 400]