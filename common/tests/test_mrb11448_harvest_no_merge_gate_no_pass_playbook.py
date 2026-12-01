"""MRB #11448: mrb_merge_gate no-pass-board playbook lives in job-mrb, not harvest."""
from __future__ import annotations

from pathlib import Path

HARVEST = (
    Path(__file__).resolve().parents[1] / ".grok" / "skills" / "harvest" / "SKILL.md"
)
JOB_MRB = (
    Path(__file__).resolve().parents[2]
    / "bob"
    / ".grok"
    / "skills"
    / "bobiverse-bob-job-mrb"
    / "SKILL.md"
)

NEEDLE = "mrb_merge_gate exit 2 no-pass-board"
EXPANDED = "retry once after gh pr comment before DONE"


def test_mrb11448_harvest_skill_has_no_merge_gate_no_pass_playbook():
    text = HARVEST.read_text(encoding="utf-8")
    assert "Do not land a second copy of a harvest-lesson MRB playbook" in text
    assert NEEDLE not in text
    assert EXPANDED not in text


def test_mrb11448_job_mrb_carries_merge_gate_no_pass_playbook():
    text = JOB_MRB.read_text(encoding="utf-8")
    assert NEEDLE in text
    assert "Do not park under" in text and "harvest" in text