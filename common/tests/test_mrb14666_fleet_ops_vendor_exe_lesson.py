"""MRB #14666: vendor agent exe hotpatch lesson lives in fleet-ops before eof."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "bobiverse-fleet-ops" / "SKILL.md"
HARVEST = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

ANCHOR = "<!-- harvest-tip:intake-in_ens_a5ebc4a00454_s2 -->"
NEEDLE = "Vendor agent exes live under `<ai root>\\bob\\vendor\\jeeves`"


def test_mrb14666_vendor_lesson_in_fleet_ops_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(ANCHOR) == 1
    start = text.index(ANCHOR)
    assert start < eof
    assert NEEDLE in text[start : start + 500]


def test_mrb14666_vendor_lesson_not_in_harvest_skill():
    harvest = HARVEST.read_text(encoding="utf-8")
    assert ANCHOR not in harvest