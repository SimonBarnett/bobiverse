"""FR #14475: cloud seats redirect BOB_JOB_WORKTREE_BASE when C: is writable but ENOSPC-low."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import repo_clone_store as rcs


def test_fr14475_redirects_when_existing_base_writable_but_low_disk(tmp_path: Path):
    install = tmp_path / "bob"
    (install / "scripts").mkdir(parents=True)
    low_c = r"C:\ai\worktrees"
    roomy = str(tmp_path / "d-wt")
    env = {"BOB_JOB_WORKTREE_BASE": low_c}
    real_try = rcs._try_ensure_writable_dir

    def min_free(path: str, e: dict) -> bool:
        if path.replace("/", "\\").rstrip("\\").lower() == low_c.lower():
            return False
        return True

    with (
        patch.object(rcs, "_cloud_job_worktree_base_candidates", lambda e: [low_c, roomy]),
        patch.object(rcs, "_try_ensure_writable_dir", side_effect=real_try),
        patch.object(rcs, "_base_volume_has_min_free", side_effect=min_free),
    ):
        got = rcs.ensure_cloud_seat_job_worktree_base(env, install)

    assert got == roomy.replace("/", "\\")
    assert env["BOB_JOB_WORKTREE_BASE"] == got


def test_fr14475_keeps_roomy_existing_base_without_fleet_rescan(tmp_path: Path):
    install = tmp_path / "bob"
    (install / "scripts").mkdir(parents=True)
    existing = str(tmp_path / "preexisting-wt")
    env = {"BOB_JOB_WORKTREE_BASE": existing}
    scanned = {"called": False}

    def fake_candidates(e: dict) -> list[str]:
        scanned["called"] = True
        return [r"C:\ai\worktrees"]

    with (
        patch.object(rcs, "_cloud_job_worktree_base_candidates", fake_candidates),
        patch.object(rcs, "_try_ensure_writable_dir", side_effect=lambda p: p == existing),
        patch.object(rcs, "_base_volume_has_min_free", return_value=True),
    ):
        got = rcs.ensure_writable_job_worktree_base(env, install)

    assert got == existing.replace("/", "\\")
    assert env["BOB_JOB_WORKTREE_BASE"] == got
    assert scanned["called"] is False


def test_fr14475_worker_skill_documents_low_disk_rescan():
    skill = (
        Path(__file__).resolve().parents[2]
        / "bob"
        / ".grok"
        / "skills"
        / "bobiverse-bob-worker"
        / "SKILL.md"
    ).read_text(encoding="utf-8")
    assert "14475" in skill or "ENOSPC" in skill
    assert "BOB_JOB_WORKTREE_BASE" in skill
    assert "MinFreeGB" in skill or "MIN_FREE_GB" in skill or "min free" in skill.lower()