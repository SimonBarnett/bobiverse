"""FR #11465: MRB skill documents ENOSPC mid-checkout and Clear + roomy BOB_JOB_WORKTREE_BASE."""
from __future__ import annotations

from pathlib import Path

MRB_SKILL = (
    Path(__file__).resolve().parents[2]
    / "bob"
    / ".grok"
    / "skills"
    / "bobiverse-bob-job-mrb"
    / "SKILL.md"
)


def test_fr11465_mrb_skill_enospc_clear_and_d_base_playbook():
    text = MRB_SKILL.read_text(encoding="utf-8")
    assert "FR #11465" in text
    assert "No space left on device" in text or "ENOSPC" in text
    assert "Clear-BobiverseJobWorktrees" in text
    assert "BOB_JOB_WORKTREE_BASE" in text
    idx = text.find("FR #11465")
    window = text[idx : idx + 2200]
    assert "D:" in window or "roomy drive" in window.lower()
    assert "worktree-create-failed:disk" in text