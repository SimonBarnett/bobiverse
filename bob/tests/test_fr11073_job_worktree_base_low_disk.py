"""FR #11073: worker ``job_worktree_base`` matches PS low-disk and data-drive redirect."""
from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "bob" / "scripts"))

import opencode_seat_contract as c  # noqa: E402

_DISKS_CD = [
    {"Root": "C:\\", "DriveType": 3},
    {"Root": "D:\\", "DriveType": 3},
]


def test_fr11073_bridge_on_system_drive_prefers_data_drive():
    bridge = r"C:\Users\simon\.grok\bob-bridge"
    base = c.job_worktree_base(
        {"BOB_BRIDGE_HOME": bridge},
        disks=_DISKS_CD,
        system_drive="C:",
        assume_free_gb=50,
    )
    assert base.replace("/", "\\").rstrip("\\").lower() == r"d:\ai\worktrees"


def test_fr11073_explicit_c_base_low_free_moves_to_data_drive():
    base = c.job_worktree_base(
        {"BOB_JOB_WORKTREE_BASE": r"C:\ai\worktrees"},
        disks=_DISKS_CD,
        system_drive="C:",
        assume_free_gb=0.02,
    )
    assert base.replace("/", "\\").rstrip("\\").lower() == r"d:\ai\worktrees"


def test_fr11073_roomy_explicit_base_kept(tmp_path: Path):
    chosen = tmp_path / "wt-base"
    chosen.mkdir()
    base = c.job_worktree_base(
        {"BOB_JOB_WORKTREE_BASE": str(chosen)},
        disks=_DISKS_CD,
        system_drive="C:",
        assume_free_gb=40,
    )
    expect = str(chosen).replace("/", "\\")
    assert base.replace("/", "\\").lower() == expect.lower()


def test_fr11073_only_system_drive_no_redirect_on_low_free():
    base = c.job_worktree_base(
        {"BOB_JOB_WORKTREE_BASE": r"C:\ai\worktrees"},
        disks=[{"Root": "C:\\", "DriveType": 3}],
        system_drive="C:",
        assume_free_gb=0.02,
    )
    assert base.replace("/", "\\").rstrip("\\").lower() == r"c:\ai\worktrees"


def test_fr11073_fr6257_refuses_bob_worker_cwd_relative_base():
    import pytest

    with pytest.raises(c.WorktreeBaseError, match="FR #6257"):
        c.job_worktree_base(
            {"BOB_JOB_WORKTREE_BASE": r"C:\ai\bob\worker\ai\worktrees"},
            disks=_DISKS_CD,
            system_drive="C:",
            assume_free_gb=50,
        )