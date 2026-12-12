"""MRB #14506: /report dict labels + digest hold merge gate lesson in job-mrb."""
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

TIP = "intake-in_ens_e8dbf2064ec4"
NEEDLE = "_depend_row_label_names in fr_hold_reason"
GATE = "digest parent hold blocks mrb_merge_gate"


def test_mrb14506_harvest_skill_has_no_depend_row_label_playbook():
    text = HARVEST.read_text(encoding="utf-8")
    assert TIP not in text
    assert NEEDLE not in text


def test_mrb14506_job_mrb_carries_depend_row_label_hold_lesson():
    text = JOB_MRB.read_text(encoding="utf-8")
    eof = text.index("<!-- harvest-lessons-eof -->")
    window = text[:eof]
    assert TIP in window
    i = window.index(NEEDLE)
    chunk = window[i : i + 200]
    assert GATE in chunk