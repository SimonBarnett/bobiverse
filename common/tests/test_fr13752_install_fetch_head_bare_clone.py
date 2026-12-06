"""FR #13752: job fetches must not use bob install when a worktree-base bare exists."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "common" / "scripts"))

import repo_clone_store as rcs  # noqa: E402


def _init_bare(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["git", "init", "--bare", "-b", "main", str(path)],
        check=True,
        capture_output=True,
    )
    return path


def _init_clone(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    bare = path.parent / (path.name + "-origin.git")
    subprocess.run(["git", "init", "--bare", "-b", "main", str(bare)], check=True, capture_output=True)
    subprocess.run(["git", "clone", str(bare), str(path)], check=True, capture_output=True)
    return path


def test_resolve_prefers_job_worktree_bare_over_bobiverse_install(tmp_path: Path):
    install = _init_clone(tmp_path / "bob")
    base = tmp_path / "worktrees"
    bare = _init_bare(base / "bobiverse" / "bobiverse.git")
    env = {"BOB_JOB_WORKTREE_BASE": str(base)}
    found = rcs.resolve_repo_clone("SimonBarnett/bobiverse", env, install_root=str(install))
    assert found == str(bare)


def test_resolve_still_uses_install_when_no_bare(tmp_path: Path):
    install = _init_clone(tmp_path / "bob")
    env: dict[str, str] = {}
    found = rcs.resolve_repo_clone("SimonBarnett/bobiverse", env, install_root=str(install))
    assert found == str(install)


def test_job_worktree_bare_paths_include_resolved_base(tmp_path: Path):
    base = tmp_path / "wtbase"
    base.mkdir()
    paths = rcs.job_worktree_bare_clone_paths(
        {"BOB_JOB_WORKTREE_BASE": str(base)},
        "bobiverse",
    )
    assert str(base / "bobiverse" / "bobiverse.git") in paths


def test_skill_and_docs_pin_fr13752_bare_before_install():
    """Seats must document bare-before-install resolve (MRB FETCH_HEAD class)."""
    mrb = (
        REPO / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"
    ).read_text(encoding="utf-8")
    assert "FR #13752" in mrb or "bobiverse.git" in mrb
    assert "FETCH_HEAD" in mrb or "bare" in mrb.lower()
    doc = (REPO / "bob" / "docs" / "opencode-windows-readiness.md").read_text(encoding="utf-8")
    assert "13752" in doc or "FETCH_HEAD" in doc