"""FR #14621: promote MRB #14618 harvest lessons to the owning skill books."""
from __future__ import annotations

from pathlib import Path

from repo_layout import REPO as REPO_ROOT

HARVEST_SKILL = REPO_ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
JOB_MRB_SKILL = REPO_ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"
GH_PROBE_TEST = REPO_ROOT / "common" / "tests" / "test_fr14568_mrb_merge_gate_gh_tty_force.py"

MRB_CHILD_NEEDLE = "Post-merge MRB child PR"
GH_PROBE_NEEDLE = "BOB_FR14568_LIVE_PROBE_PR"
INTAKE_MARKER_MRB = "harvest-tip:intake-in_4a8563d5f61b42f7"
INTAKE_MARKER_GH = "harvest-tip:intake-in_d709a9f5504d4fb2"


def _read_skill(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig")


def test_fr14621_mrb_child_playbook_in_job_mrb_not_harvest():
    harvest = _read_skill(HARVEST_SKILL)
    job_mrb = _read_skill(JOB_MRB_SKILL)
    assert MRB_CHILD_NEEDLE not in harvest
    assert INTAKE_MARKER_MRB in job_mrb
    assert MRB_CHILD_NEEDLE in job_mrb
    assert "skill-harvest-log" in job_mrb
    assert "Do not park under `common/.grok/skills/harvest`" in job_mrb


def test_fr14621_gh_probe_playbook_in_harvest():
    harvest = _read_skill(HARVEST_SKILL)
    assert INTAKE_MARKER_GH in harvest
    assert GH_PROBE_NEEDLE in harvest
    assert "pytest.skip" in harvest


def test_fr14621_gh_probe_test_pins_env_override_and_skip():
    body = GH_PROBE_TEST.read_text(encoding="utf-8-sig")
    assert "BOB_FR14568_LIVE_PROBE_PR" in body
    assert "fr14568_live_probe_pr_number" in body
    assert "pytest.skip" in body
    assert 'state != "OPEN"' in body or "state is" in body