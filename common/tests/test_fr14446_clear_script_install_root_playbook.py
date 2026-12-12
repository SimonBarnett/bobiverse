"""FR #14446: disk Clear playbook must not use ..\\scripts from install root (cloud CWD)."""
from __future__ import annotations

from pathlib import Path

from repo_layout import ROOT

FR_SKILL = ROOT / "bob/.grok/skills/bobiverse-bob-job-fr/SKILL.md"
MRB_SKILL = ROOT / "bob/.grok/skills/bobiverse-bob-job-mrb/SKILL.md"
WORKER_SEAT = (
    ROOT / "bob/agents/worker/.grok/skills/bobiverse-worker-seat/SKILL.md"
)
CLEAR = ROOT / "common/scripts/Clear-BobiverseJobWorktrees.ps1"
SEAT_DISK = ROOT / "common/scripts/Clear-BobiverseSeatDisk.ps1"

BAD_CLEAR = r"..\scripts\Clear-BobiverseJobWorktrees"
BAD_SEAT = r"..\scripts\Clear-BobiverseSeatDisk"
GOOD_COMMON = "common\\scripts\\Clear-BobiverseJobWorktrees"
GOOD_SEAT_COMMON = "common\\scripts\\Clear-BobiverseSeatDisk"
WORKER_REL = r"..\common\scripts\Clear-BobiverseJobWorktrees"


def test_fr14446_job_skills_use_common_scripts_not_parent_scripts():
    for label, path in (("fr", FR_SKILL), ("mrb", MRB_SKILL)):
        text = path.read_text(encoding="utf-8")
        assert BAD_CLEAR not in text, f"{label} still has parent scripts Clear path"
        assert BAD_SEAT not in text, f"{label} still has parent scripts SeatDisk path"
        assert GOOD_COMMON in text, f"{label} missing common scripts Clear path"
        assert "FR #14446" in text
    fr_text = FR_SKILL.read_text(encoding="utf-8")
    assert GOOD_SEAT_COMMON in fr_text


def test_fr14446_worker_seat_uses_worker_relative_common_scripts():
    text = WORKER_SEAT.read_text(encoding="utf-8")
    assert BAD_CLEAR not in text
    assert BAD_SEAT not in text
    assert WORKER_REL in text
    assert r"..\common\scripts\Clear-BobiverseSeatDisk" in text
    assert "FR #14446" in text


def test_fr14446_clear_ps1_examples_use_install_root_common_scripts():
    for script in (CLEAR, SEAT_DISK):
        text = script.read_text(encoding="utf-8")
        assert BAD_CLEAR not in text and BAD_SEAT not in text
        assert ".\\common\\scripts\\" in text or GOOD_COMMON in text