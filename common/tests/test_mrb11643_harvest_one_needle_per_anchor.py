"""MRB #11643: pin harvest tip in_ens_4b973c064408 (one needle per anchor, forward window)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

ANCHOR = "<!-- harvest-tip:intake-in_ens_4b973c064408 -->"
NEEDLE = (
    "Per harvest-tip anchor, pin one needle per tip in a forward window "
    "--- never bundle bullets from earlier tips under a later anchor."
)


def test_mrb11643_harvest_one_needle_per_anchor_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(ANCHOR) == 1
    start = text.index(ANCHOR)
    assert start < eof
    window = text[start : start + 500]
    assert NEEDLE in window