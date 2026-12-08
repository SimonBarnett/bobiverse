"""MRB #14125: DIRTY FIX front-door digest lesson MOVED from harvest #14125 to job-mrb."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MRB_SKILL = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"
HARVEST_SKILL = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"

TIP = "<!-- harvest-tip:intake-in_ens_59c9e5585594 MOVED from harvest PR #14125 -->"
NEEDLE = "WEBHOOKS_INDEX"
MODULE = "test_fr_front_door_downloads.py"


def test_mrb14125_dirty_fix_front_door_lesson_contiguous():
    text = MRB_SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert text.count(TIP) == 1
    start = text.index(TIP)
    window = text[start : start + 620]
    assert NEEDLE in window
    assert MODULE in window
    assert "common/.grok/skills/harvest" in window


def test_mrb14125_harvest_skill_lacks_dirty_fix_front_door_tip():
    text = HARVEST_SKILL.read_text(encoding="utf-8")
    assert "in_ens_59c9e5585594" not in text
    assert "DIRTY FIX on front-door digest child" not in text