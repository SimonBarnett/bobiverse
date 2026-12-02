"""MRB #11693: pin MOVED MRB playbook harvest-absence lesson (intake in_ens_eb301329387e)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MRB_SKILL = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"
HARVEST_SKILL = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"

TIP = "<!-- harvest-tip:intake-in_ens_eb301329387e -->"
NEEDLE = "pin harvest absence with pytest asserting TIP/NEEDLE absent from common harvest SKILL"


def test_mrb11693_moved_pin_absence_lesson_contiguous():
    """Lesson lives in bobiverse-bob-job-mrb Harvested lessons, not harvest SKILL."""
    text = MRB_SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert text.count(TIP) == 1
    assert text.count(NEEDLE) == 1
    start = text.index(TIP)
    window = text[start : start + max(400, len(NEEDLE) + 64)]
    assert NEEDLE in window
    assert "common/.grok/skills/harvest" in window or "common harvest SKILL" in window


def test_mrb11693_harvest_skill_lacks_moved_pin_absence_tip():
    """Duplicate harvest copy must not return after MOVED (class of FR #11653 / MRB #11687)."""
    text = HARVEST_SKILL.read_text(encoding="utf-8")
    assert TIP not in text
    assert NEEDLE not in text