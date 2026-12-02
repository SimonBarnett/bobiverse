"""MRB #11792: fleet airc install must read airc.json update before defaulting cap lesson."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "airc" / ".grok" / "skills" / "bobiverse-airc" / "SKILL.md"

ANCHOR = "<!-- harvest-tip:intake-in_ens_9f35c1c70050 -->"
NEEDLE = (
    "Fleet airc install must read config\\airc.json update before defaulting the cap to on"
)


def test_mrb11792_intake_lesson_single_anchor_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(ANCHOR) == 1
    start = text.index(ANCHOR)
    assert start < eof
    window = text[start : start + 400]
    assert NEEDLE in window