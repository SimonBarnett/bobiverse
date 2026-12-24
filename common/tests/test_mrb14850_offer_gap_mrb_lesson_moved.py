"""MRB #14850: MOVED offer-gap MRB lesson from harvest to bobiverse-bob-job-mrb."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MRB_SKILL = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"
HARVEST_SKILL = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"

TIP = "<!-- harvest-tip:intake-in_ee6a8da9f31e4572"
NEEDLE = "mirror FR #14765 pin+unpin pair"


def test_mrb14850_moved_lesson_contiguous_in_job_mrb():
    text = MRB_SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert TIP in text
    assert text.count(NEEDLE) == 1
    start = text.index(TIP)
    window = text[start : start + max(480, len(NEEDLE) + 120)]
    assert NEEDLE in window


def test_mrb14850_harvest_skill_lacks_offer_gap_mrb_lesson():
    text = HARVEST_SKILL.read_text(encoding="utf-8")
    assert TIP not in text
    assert NEEDLE not in text