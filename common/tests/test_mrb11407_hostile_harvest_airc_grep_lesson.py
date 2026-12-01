"""MRB #11407: pin AIRC-HIDE-04 pre-implementation grep lesson before harvest-lessons-eof."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

ANCHOR = "<!-- harvest-tip:intake-in_ens_d72488d0234e -->"
NEEDLE = (
    "Before implementing AIRC-HIDE-04 resolver FRs, grep main for "
    "Resolve-BobiverseAircServiceControlScript and test_fr11382"
)


def test_mrb11407_airc_hide_grep_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(ANCHOR) == 1
    start = text.index(ANCHOR)
    assert start < eof
    assert NEEDLE in text[start : start + 400]