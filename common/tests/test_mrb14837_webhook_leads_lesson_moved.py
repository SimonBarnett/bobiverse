"""MRB #14837: webhook_leads debug lesson MOVED from harvest #14837 to job-mrb."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MRB_SKILL = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"
HARVEST_SKILL = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"

TIP = "<!-- harvest-tip:intake-in_6e20c6aebeeb4ad3 MOVED from harvest PR #14837 -->"
NEEDLE = "home_card_leads vs webhook opening paragraph"


def test_mrb14837_webhook_leads_lesson_contiguous():
    text = MRB_SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert text.count(TIP) == 1
    start = text.index(TIP)
    window = text[start : start + 520]
    assert NEEDLE in window
    assert "test_webhook_leads" in window
    assert "common/.grok/skills/harvest" in window


def test_mrb14837_harvest_skill_lacks_webhook_leads_tip():
    text = HARVEST_SKILL.read_text(encoding="utf-8")
    assert "in_6e20c6aebeeb4ad3" not in text
    assert NEEDLE not in text