"""MRB #13556 MOVED: test-only FR merge-base ear_cloud_workers playbook."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WT_SKILL = Path(os.environ.get("BOB_MRB13556_SKILL", ""))
MRB_SKILL = (
    WT_SKILL
    if WT_SKILL.is_file()
    else ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"
)
HARVEST_SKILL = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"

TIP = "<!-- harvest-tip:intake-in_ens_da79f0eb546d -->"
NEEDLE = "confirm ear_cloud_workers helpers on merge-base before PASS"


def test_mrb13556_test_only_fr_merge_base_lesson_contiguous():
    """Lesson lives in bobiverse-bob-job-mrb (MOVED from harvest #13556), not harvest SKILL."""
    text = MRB_SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert text.count(TIP) == 1
    assert text.count(NEEDLE) == 1
    start = text.index(TIP)
    window = text[start : start + max(400, len(NEEDLE) + 80)]
    assert "downloaded tip + main-base module" in window
    assert "common/.grok/skills/harvest" in window


def test_mrb13556_harvest_skill_lacks_test_only_fr_tip():
    """Wrong-book harvest tip #13556 must not land the MRB playbook in harvest (CAST IRON line 267)."""
    text = HARVEST_SKILL.read_text(encoding="utf-8")
    assert TIP not in text
    assert NEEDLE not in text
