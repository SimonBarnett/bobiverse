"""MRB #14814: bobairc columns MRB playbook MOVED from harvest to bobiverse-bob-job-mrb."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HARVEST_SKILL = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
MRB_SKILL = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"

TIP_MOVED = "<!-- harvest-tip:intake-in_750270fca784468b MOVED from harvest PR #14814 -->"
NEEDLE = "catalog.size and columns.size separate"
FORBIDDEN_TIP = "<!-- harvest-tip:intake-in_750270fca784468b -->"


def test_mrb14814_harvest_lacks_bobairc_columns_mrb_playbook():
    text = HARVEST_SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert FORBIDDEN_TIP not in text
    assert NEEDLE not in text


def test_mrb14814_job_mrb_hosts_bobairc_columns_playbook():
    text = MRB_SKILL.read_text(encoding="utf-8")
    assert text.count(TIP_MOVED) == 1
    start = text.index(TIP_MOVED)
    window = text[start : start + max(480, len(NEEDLE) + 96)]
    assert NEEDLE in window
    assert "PR #14813" in window