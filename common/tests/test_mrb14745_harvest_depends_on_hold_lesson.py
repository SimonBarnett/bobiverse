"""MRB #14745 MOVED: Depends-on parent hold lesson in job-mrb, not harvest."""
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

NEEDLE = "rewrite-only"
EXPANDED = "Depends-on parent with label hold blocks mrb_merge_gate"
INTAKE_ANCHOR = "harvest-tip:intake-in_524d04b51bba4241"


def test_mrb14745_harvest_skill_has_no_depends_on_hold_playbook():
    text = HARVEST.read_text(encoding="utf-8")
    assert "Do not land a second copy of a harvest-lesson MRB playbook" in text
    assert INTAKE_ANCHOR not in text
    assert EXPANDED not in text


def test_mrb14745_job_mrb_carries_depends_on_hold_playbook():
    text = JOB_MRB.read_text(encoding="utf-8")
    assert INTAKE_ANCHOR in text
    assert NEEDLE in text
    assert EXPANDED in text
    assert "DONE PASS without auto-merge" in text