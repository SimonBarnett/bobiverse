"""FR #14929 / MRB lesson MOVED from harvest: pin clear_fingerprint playbook home."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WT_SKILL = Path(os.environ.get("BOB_MRB14929_SKILL", ""))
MRB_SKILL = (
    WT_SKILL
    if WT_SKILL.is_file()
    else ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"
)
HARVEST_SKILL = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"

TIP = "<!-- harvest-tip:intake-in_b515503420424486 MOVED from harvest PR #14929 -->"
NEEDLE = (
    "pin `clear_fingerprint_state` only on successful close with ops home wired from "
    "`ticket_closure` `ops_home(chair,digest)`"
)


def test_mrb14929_idle_with_open_work_clear_fingerprint_lesson_contiguous():
    text = MRB_SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert text.count(TIP) == 1
    assert text.count(NEEDLE) == 1
    start = text.index(TIP)
    window = text[start : start + max(500, len(NEEDLE) + 96)]
    assert "test_fr14702_idle_with_open_work_lifecycle" in window
    assert "common/.grok/skills/harvest" in window


def test_fr14929_harvest_skill_lacks_idle_with_open_work_clear_fingerprint_tip():
    text = HARVEST_SKILL.read_text(encoding="utf-8")
    assert "<!-- harvest-tip:intake-in_b515503420424486 -->" not in text
    assert NEEDLE not in text