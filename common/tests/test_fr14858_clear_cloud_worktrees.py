"""FR #14858: Clear must reclaim stale registered cloud-worktrees seats."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "common" / "scripts" / "Clear-BobiverseJobWorktrees.ps1"

WIN = pytest.mark.skipif(
    sys.platform != "win32" or not shutil.which("powershell"),
    reason="needs Windows PowerShell",
)


def _run_clear(repo: Path, env: dict[str, str] | None = None, *extra: str) -> subprocess.CompletedProcess[str]:
    merged = os.environ.copy()
    if env:
        merged.update(env)
    cmd = [
        "powershell",
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(SCRIPT),
        "-RepoRoot",
        str(repo),
        "-SkipSeatDisk",
        *extra,
    ]
    return subprocess.run(cmd, capture_output=True, text=True, timeout=120, env=merged)


def _load_functions_ps(script: Path, body: str) -> str:
    """Load only function definitions; dot-sourcing the script runs a full Clear pass."""
    return (
        "$ErrorActionPreference='Stop'; "
        f"$raw = Get-Content -LiteralPath '{script}' -Raw; "
        "$fn = ($raw -split '(?m)^if \\(-not \\$RepoRoot\\)')[0]; "
        "Invoke-Expression $fn; "
        + body
    )


def test_fr14858_clear_script_cloud_seat_helpers_pinned():
    text = SCRIPT.read_text(encoding="utf-8")
    assert "function Test-IsCloudSeatWorktreePath" in text
    assert "FR #14858" in text
    assert "cloud-seat-clean" in text


@WIN
def test_fr14858_force_removes_registered_cloud_worktree_with_fresh_marker(tmp_path: Path):
    ai = tmp_path / "ai"
    install = ai / "bob"
    cloud = ai / "cloud-worktrees" / "flamingo-cloud1-14858"
    install.mkdir(parents=True)
    subprocess.run(["git", "init", "-b", "main", str(install)], check=True, capture_output=True)
    subprocess.run(
        ["git", "-C", str(install), "commit", "--allow-empty", "-m", "init"],
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "-C", str(install), "worktree", "add", "--detach", str(cloud), "main"],
        check=True,
        capture_output=True,
    )
    marker = cloud / ".bobiverse-seat"
    marker.write_text(
        json.dumps({"nick": "flamingo-cloud1", "pid": 999999, "issue": 1, "repo": "SimonBarnett/bobiverse"}),
        encoding="utf-8",
    )
    fresh = datetime.now(timezone.utc)
    os.utime(marker, (fresh.timestamp(), fresh.timestamp()))

    env = {
        "BOB_JOB_WORKTREE_BASE": str(tmp_path / "worktrees"),
        "BOB_AI_ROOT": str(ai),
    }
    r = _run_clear(install, env, "-Force", "-MinFreeGB", "0")
    out = (r.stdout or "") + (r.stderr or "")
    assert r.returncode == 0, out
    assert "removed=" in out
    assert not cloud.exists(), out
    listed = subprocess.run(
        ["git", "-C", str(install), "worktree", "list", "--porcelain"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert "flamingo-cloud1-14858" not in listed


@WIN
def test_fr14858_cloud_seat_path_matches_job_tree_helper():
    body = (
        "$p = 'C:\\ai\\cloud-worktrees\\flamingo-cloud1-14858'\n"
        "if (-not (Test-IsCloudSeatWorktreePath $p)) { exit 5 }\n"
        "$root = 'C:\\ai\\bob'\n"
        "$keep = ''\n"
        "if (-not (Test-IsJobWorktreePath $p $root $keep)) { exit 6 }\n"
        "Write-Output ok\n"
    )
    run = subprocess.run(
        [
            "powershell",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-Command",
            _load_functions_ps(SCRIPT, body),
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert run.returncode == 0, (run.stdout or "") + (run.stderr or "")


@WIN
def test_fr14858_force_keeps_dirty_cloud_worktree(tmp_path: Path):
    ai = tmp_path / "ai"
    install = ai / "bob"
    cloud = ai / "cloud-worktrees" / "flamingo-cloud1-dirty"
    install.mkdir(parents=True)
    subprocess.run(["git", "init", "-b", "main", str(install)], check=True, capture_output=True)
    subprocess.run(
        ["git", "-C", str(install), "commit", "--allow-empty", "-m", "init"],
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "-C", str(install), "worktree", "add", "--detach", str(cloud), "main"],
        check=True,
        capture_output=True,
    )
    (cloud / "local-edit.txt").write_text("dirty", encoding="utf-8")

    env = {
        "BOB_JOB_WORKTREE_BASE": str(tmp_path / "worktrees"),
        "BOB_AI_ROOT": str(ai),
    }
    r = _run_clear(install, env, "-Force", "-MinFreeGB", "0")
    out = (r.stdout or "") + (r.stderr or "")
    assert r.returncode == 0, out
    assert cloud.exists(), out