"""MRB #13779: parallel WTS fold / digest-hold playbook lives in job-mrb, not harvest."""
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

NEEDLE = "Parallel WTS rename fold"
CODERABBIT_NEEDLE = "WTS EntryPoint vs CodeRabbit"
DIGEST_HOLD = "digest #13738 with label hold blocks merge"


def test_mrb13779_harvest_skill_has_no_wts_fold_playbook():
    text = HARVEST.read_text(encoding="utf-8")
    assert "Do not land a second copy of a harvest-lesson MRB playbook" in text
    assert NEEDLE not in text
    assert CODERABBIT_NEEDLE not in text
    assert DIGEST_HOLD not in text


def test_mrb13779_job_mrb_carries_wts_fold_playbook():
    text = JOB_MRB.read_text(encoding="utf-8")
    assert NEEDLE in text
    assert CODERABBIT_NEEDLE in text
    assert DIGEST_HOLD in text
    assert "Do not park under" in text and "harvest" in text
