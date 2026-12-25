"""MRB #14876 MOVED: stale vendored HTML assert playbook in job-mrb, not harvest."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
JOB_MRB = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"

INTAKE_ANCHOR = "harvest-tip:intake-in_f7dd63bb34d0409c"
NEEDLE = "grep vendored"


def test_mrb14876_harvest_skill_lacks_stale_html_playbook():
    text = HARVEST.read_text(encoding="utf-8")
    assert "Do not land a second copy of a harvest-lesson MRB playbook" in text
    assert INTAKE_ANCHOR not in text
    assert NEEDLE not in text


def test_mrb14876_job_mrb_carries_stale_html_playbook():
    text = JOB_MRB.read_text(encoding="utf-8")
    assert INTAKE_ANCHOR in text
    idx = text.index(INTAKE_ANCHOR)
    window = text[idx : idx + 420]
    assert NEEDLE in window
    assert "test_fr10080" in window
    assert "Do not park under `common/.grok/skills/harvest`" in window