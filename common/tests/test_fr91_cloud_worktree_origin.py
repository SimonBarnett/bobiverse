"""FR SimonBarnett/jeeves-mcp#91: cloud worktree origin matches the job repo."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

import ear_cloud_workers as ecw

_GIT_ENV = {
    **os.environ,
    "GIT_AUTHOR_NAME": "t",
    "GIT_AUTHOR_EMAIL": "t@t",
    "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@t",
}


def _init_bare(remote_dir: Path) -> None:
    remote_dir.mkdir(parents=True)
    subprocess.run(["git", "init", "--bare"], cwd=remote_dir, check=True, capture_output=True)


def _init_repo_with_remote(path: Path, bare: Path) -> None:
    path.mkdir(parents=True)
    subprocess.run(["git", "init"], cwd=path, check=True, capture_output=True)
    subprocess.run(
        ["git", "commit", "--allow-empty", "-m", "seed"],
        cwd=path,
        check=True,
        capture_output=True,
        env=_GIT_ENV,
    )
    subprocess.run(["git", "branch", "-M", "main"], cwd=path, check=True, capture_output=True)
    subprocess.run(
        ["git", "remote", "add", "origin", str(bare)],
        cwd=path,
        check=True,
        capture_output=True,
    )
    subprocess.run(["git", "push", "-u", "origin", "main"], cwd=path, check=True, capture_output=True)


def _origin_url(worktree: Path) -> str:
    out = subprocess.check_output(
        ["git", "-C", str(worktree), "remote", "get-url", "origin"],
        text=True,
    )
    return out.strip()


def test_fr91_prepare_seat_workspace_sets_origin_for_foreign_repo(tmp_path: Path):
    bob_bare = tmp_path / "bobiverse.git"
    _init_bare(bob_bare)
    bob = tmp_path / "bobiverse"
    _init_repo_with_remote(bob, bob_bare)

    path = ecw.prepare_seat_workspace(
        str(bob),
        "flamingo-cloud2",
        "91",
        repo="SimonBarnett/jeeves-mcp",
    )
    wt = Path(path)
    assert wt.is_dir()
    assert _origin_url(wt).endswith("jeeves-mcp.git")
    assert "bobiverse" not in _origin_url(wt).casefold()


def test_fr91_ensure_worktree_origin_repairs_existing_worktree(tmp_path: Path):
    bob_bare = tmp_path / "bobiverse.git"
    _init_bare(bob_bare)
    bob = tmp_path / "bobiverse"
    _init_repo_with_remote(bob, bob_bare)
    wt = bob.parent / "cloud-worktrees" / "flamingo-cloud2-86"
    wt.parent.mkdir(parents=True)
    subprocess.run(
        ["git", "-C", str(bob), "worktree", "add", "--detach", str(wt), "main"],
        check=True,
        capture_output=True,
    )
    assert "bobiverse" in _origin_url(wt).casefold()

    ecw.ensure_worktree_origin(wt, "SimonBarnett/jeeves-mcp")
    assert _origin_url(wt).endswith("jeeves-mcp.git")


def test_fr91_bobiverse_job_leaves_origin_unchanged(tmp_path: Path):
    bare = tmp_path / "bobiverse.git"
    _init_bare(bare)
    bob = tmp_path / "bobiverse"
    _init_repo_with_remote(bob, bare)
    wt = bob.parent / "cloud-worktrees" / "flamingo-cloud1-1"
    wt.parent.mkdir(parents=True)
    subprocess.run(
        ["git", "-C", str(bob), "worktree", "add", "--detach", str(wt), "main"],
        check=True,
        capture_output=True,
    )
    before = _origin_url(wt)
    ecw.ensure_worktree_origin(wt, "SimonBarnett/bobiverse")
    assert _origin_url(wt) == before