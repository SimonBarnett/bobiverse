"""FR #13581: FETCH_HEAD / git metadata writability skips fleet install for cloud seats."""
from __future__ import annotations

from pathlib import Path

import repo_clone_store as rcs


def test_git_refs_heads_writable_false_when_git_dir_not_writable(
    tmp_path: Path, monkeypatch
):
    install = tmp_path / "bob"
    git_dir = install / ".git"
    git_dir.mkdir(parents=True)
    (git_dir / "refs" / "heads").mkdir(parents=True)

    def fake_probe(_path: Path, name: str) -> bool:
        return name != ".bob_git_meta_write_probe"

    monkeypatch.setattr(rcs, "_git_dir_probe_writable", fake_probe)
    assert rcs.git_refs_heads_writable(install) is False


def test_resolve_skips_install_when_metadata_probe_fails(tmp_path: Path, monkeypatch):
    install = tmp_path / "bob"
    (install / ".git" / "refs" / "heads").mkdir(parents=True)
    bridge = tmp_path / "bridge"
    bare_parent = bridge / "repos"
    bare_parent.mkdir(parents=True)
    bare = bare_parent / "bobiverse.git"
    bare.mkdir()
    (bare / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    (bare / "objects").mkdir()
    monkeypatch.setattr(rcs, "git_refs_heads_writable", lambda _p: False)
    env = {"BOB_BRIDGE_HOME": str(bridge)}
    found = rcs.resolve_repo_clone("SimonBarnett/bobiverse", env, install_root=install)
    assert found.replace("\\", "/") == str(bare).replace("\\", "/")


def test_job_worktree_clone_store_under_base():
    env = {"BOB_JOB_WORKTREE_BASE": r"D:\ai\worktrees"}
    assert rcs.job_worktree_clone_store("bobiverse", env).endswith(
        r"_repo-clones\bobiverse"
    )


def test_job_worktree_clone_store_refuses_drive_root():
    assert rcs.job_worktree_clone_store("bobiverse", {"BOB_JOB_WORKTREE_BASE": "D:\\"}) == ""


def test_prime_bobiverse_repo_clone_env_pins_bridge_clone(tmp_path: Path, monkeypatch):
    install = tmp_path / "bob"
    (install / ".git" / "refs" / "heads").mkdir(parents=True)
    bridge = tmp_path / "bridge"
    bare = bridge / "repos" / "bobiverse.git"
    bare.mkdir(parents=True)
    (bare / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    (bare / "objects").mkdir()
    monkeypatch.setattr(rcs, "git_refs_heads_writable", lambda _p: False)

    def fake_ensure(*_a, **_k):
        return str(bare), "", ""

    monkeypatch.setattr(rcs, "ensure_repo_clone", fake_ensure)
    env: dict[str, str] = {"BOB_BRIDGE_HOME": str(bridge)}
    rcs.prime_bobiverse_repo_clone_env(env, install, provision=True)
    assert env.get("BOB_REPO_CLONE_bobiverse") == str(bare)