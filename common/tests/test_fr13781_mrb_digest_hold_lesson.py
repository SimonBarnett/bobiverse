"""FR #13781 / MRB #13742: held fr-digest MRB playbook lives in job-mrb, not harvest."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WT_SKILL = Path(os.environ.get("BOB_FR13781_MRB_SKILL", ""))
MRB_SKILL = (
    WT_SKILL
    if WT_SKILL.is_file()
    else ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"
)
HARVEST_SKILL = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"

TIP = "<!-- harvest-tip:intake-in_ens_48939e0505d7 -->"
NEEDLE = "arm auto-merge until the operator removes `hold` from the digest parent"


def test_fr13781_mrb_digest_hold_lesson_contiguous():
    """Lesson MOVED from harvest intake #13781 to bobiverse-bob-job-mrb."""
    text = MRB_SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert text.count(TIP) == 1
    assert text.count(NEEDLE) == 1
    start = text.index(TIP)
    window = text[start : start + max(700, len(NEEDLE) + 64)]
    assert "removes `hold` from the digest parent" in window
    assert "common/.grok/skills/harvest" in window


def test_fr13781_harvest_skill_lacks_mrb_digest_hold_tip():
    """Harvest CAST IRON: no second MRB playbook copy in harvest SKILL."""
    text = HARVEST_SKILL.read_text(encoding="utf-8")
    assert TIP not in text
    assert NEEDLE not in text
