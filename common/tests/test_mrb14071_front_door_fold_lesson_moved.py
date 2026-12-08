"""MRB #14071: DIRTY front-door fold lesson MOVED from harvest #14070 to job-mrb."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MRB_SKILL = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"
HARVEST_SKILL = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"

TIP = "<!-- harvest-tip:intake-in_ens_65a15181c80a MOVED from harvest PR #14070 -->"
NEEDLE = "test_fr_front_door_downloads.py"
WEBHOOK_PIN = "test_webhook_leads"


def test_mrb14071_front_door_fold_lesson_contiguous():
    text = MRB_SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert text.count(TIP) == 1
    start = text.index(TIP)
    window = text[start : start + 520]
    assert NEEDLE in window
    assert WEBHOOK_PIN in window
    assert "\\test_webhook_leads" not in window
    assert "common/.grok/skills/harvest" in window


def test_mrb14071_harvest_skill_lacks_front_door_fold_tip():
    text = HARVEST_SKILL.read_text(encoding="utf-8")
    assert "in_ens_65a15181c80a" not in text
    assert "DIRTY MRB shared front-door test module" not in text