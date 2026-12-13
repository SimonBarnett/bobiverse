"""MRB #14513: closed linked FR hold skip lesson in job-mrb."""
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

TIP = "intake-in_ens_c33c58b2f142"
NEEDLE = "resolve_linked_fr_hold skips closed linked issue hold labels"
HOSTILE = "test_linked_fr_hold_ignored_when_linked_issue_closed_fr10105"


def test_mrb14513_harvest_skill_has_no_closed_linked_hold_playbook():
    text = HARVEST.read_text(encoding="utf-8")
    assert TIP not in text
    assert NEEDLE not in text


def test_mrb14513_job_mrb_carries_closed_linked_fr_hold_lesson():
    text = JOB_MRB.read_text(encoding="utf-8")
    eof = text.index("<!-- harvest-lessons-eof -->")
    window = text[:eof]
    assert TIP in window
    i = window.index(NEEDLE)
    chunk = window[i : i + 450]
    assert "FR #10105" in chunk
    assert HOSTILE in chunk