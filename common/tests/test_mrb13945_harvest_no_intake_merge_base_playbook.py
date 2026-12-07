"""MRB #13945: intake.py merge-base playbook MOVED from harvest to job-mrb."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MRB_SKILL = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"
HARVEST_SKILL = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"

NEEDLE = "intake_gitjobs"


def test_mrb13945_job_mrb_intake_merge_base_lesson_contiguous():
    text = MRB_SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert "in_ens_241418cb4a40" in text
    assert NEEDLE in text
    start = text.index("in_ens_241418cb4a40")
    window = text[start : start + 520]
    assert "merge-base" in window
    assert "common/.grok/skills/harvest" in window


def test_mrb13945_harvest_skill_lacks_intake_merge_base_tip():
    text = HARVEST_SKILL.read_text(encoding="utf-8")
    assert (
        "Before PASS on intake.py FRs diff tip intake against merge-base main"
        not in text
    )
    assert "in_ens_241418cb4a40" not in text
