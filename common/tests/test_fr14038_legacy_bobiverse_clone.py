"""FR #14038: resolve legacy bobiverse-clone under agentic_irc worktrees."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "common" / "scripts"))

import repo_clone_store as rcs  # noqa: E402
import job_install_clone_playbook as playbook  # noqa: E402

WORKER_SKILL = REPO / "bob" / ".grok" / "skills" / "bobiverse-bob-worker" / "SKILL.md"
DOC = REPO / "bob" / "docs" / "opencode-windows-readiness.md"
FLEET_OPS = REPO / "common" / ".grok" / "skills" / "bobiverse-fleet-ops" / "SKILL.md"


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


def test_fr14038_bare_paths_include_clone_suffix(tmp_path: Path):
    base = tmp_path / "worktrees"
    paths = rcs.job_worktree_bare_clone_paths(
        {"BOB_JOB_WORKTREE_BASE": str(base)},
        "bobiverse",
    )
    assert str(base / "bobiverse" / "bobiverse.git") in paths
    assert str(base / "bobiverse" / "bobiverse-clone") in paths


def test_fr14038_resolve_prefers_dot_git_over_clone_on_same_base(tmp_path: Path):
    install = _init_clone(tmp_path / "bob")
    base = tmp_path / "worktrees"
    bare_git = _init_bare(base / "bobiverse" / "bobiverse.git")
    _init_bare(base / "bobiverse" / "bobiverse-clone")
    env = {"BOB_JOB_WORKTREE_BASE": str(base)}
    found = rcs.resolve_repo_clone("SimonBarnett/bobiverse", env, install_root=str(install))
    assert found == str(bare_git)


def test_fr14038_resolve_prefers_legacy_bobiverse_clone(tmp_path: Path, monkeypatch):
    install = _init_clone(tmp_path / "bob")
    legacy_base = tmp_path / "agentic_irc" / "worktrees"
    legacy_clone = _init_bare(legacy_base / "bobiverse" / "bobiverse-clone")
    env = {"BOB_JOB_WORKTREE_BASE": str(tmp_path / "empty-worktrees")}

    def fake_legacy(_env):
        return [str(legacy_base)]

    monkeypatch.setattr(rcs, "_legacy_operator_worktree_bases", fake_legacy)
    found = rcs.resolve_repo_clone("SimonBarnett/bobiverse", env, install_root=str(install))
    assert found == str(legacy_clone)


def test_fr14038_playbook_mentions_legacy_agentic_path():
    lines = playbook.seat_clone_playbook_lines(r"C:\ai\bob", r"D:\ai\worktrees")
    joined = "\n".join(lines)
    assert "bobiverse-clone" in joined
    assert "agentic_irc" in joined


def test_fr14038_docs_pin_legacy_clone_resolve():
    worker = WORKER_SKILL.read_text(encoding="utf-8")
    assert "14038" in worker or "bobiverse-clone" in worker
    doc = DOC.read_text(encoding="utf-8")
    assert "14038" in doc or "bobiverse-clone" in doc
    ops = FLEET_OPS.read_text(encoding="utf-8")
    assert "14038" in ops or "bobiverse-clone" in ops