"""FR #13550: cloud seats must not use a fleet install whose refs/heads are read-only."""
from __future__ import annotations

import subprocess
from pathlib import Path

import ear_cloud_workers as ecw
import pytest


def _init_bare(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["git", "init", "--bare", "-b", "main", str(path)],
        check=True,
        capture_output=True,
    )
    return path


def test_resolve_repo_clone_skips_readonly_install_root(tmp_path: Path, monkeypatch):
    import repo_clone_store as rcs

    install = tmp_path / "bob"
    (install / ".git" / "refs" / "heads").mkdir(parents=True)
    monkeypatch.setattr(rcs, "git_refs_heads_writable", lambda _p: False)
    bridge = tmp_path / "bridge"
    bare = _init_bare(bridge / "repos" / "bobiverse.git")
    env = {"BOB_BRIDGE_HOME": str(bridge)}
    assert rcs.resolve_repo_clone("SimonBarnett/bobiverse", env, install_root=install) == str(
        bare
    )


def test_resolve_repo_clone_uses_writable_install_root(tmp_path: Path):
    import repo_clone_store as rcs

    install = tmp_path / "bob"
    (install / ".git" / "refs" / "heads").mkdir(parents=True)
    assert rcs.resolve_repo_clone("SimonBarnett/bobiverse", {}, install_root=install) == str(
        install
    )


def test_prime_cloud_seat_sets_bob_repo_clone_when_install_readonly(tmp_path: Path, monkeypatch):
    import repo_clone_store as rcs

    install = tmp_path / "bob"
    (install / "config").mkdir(parents=True)
    (install / ".git" / "refs" / "heads").mkdir(parents=True)
    bridge = tmp_path / "bridge"
    bare = _init_bare(bridge / "repos" / "bobiverse.git")
    monkeypatch.setattr(rcs, "git_refs_heads_writable", lambda _p: False)
    env: dict[str, str] = {"BOB_BRIDGE_HOME": str(bridge), "USERPROFILE": str(tmp_path / "u")}
    ecw.prime_cloud_seat_config(env, install)
    assert env["BOB_CONFIG_DIR"] == str(install / "config")
    assert env.get("BOB_REPO_CLONE_bobiverse") == str(bare)


def test_workspace_for_repo_prefers_bridge_clone_over_readonly_install(
    tmp_path: Path, monkeypatch
):
    import repo_clone_store as rcs

    install = tmp_path / "bob"
    (install / ".git").mkdir(parents=True)
    bridge = tmp_path / "bridge"
    bare = _init_bare(bridge / "repos" / "bobiverse.git")
    monkeypatch.setattr(rcs, "git_refs_heads_writable", lambda root: str(root) != str(install))
    env = {"BOB_BRIDGE_HOME": str(bridge)}
    found = ecw.workspace_for_repo("SimonBarnett/bobiverse", install_root=install, env=env)
    assert found.replace("\\", "/") == str(bare).replace("\\", "/")


def test_git_refs_heads_writable_true_on_bare(tmp_path: Path):
    import repo_clone_store as rcs

    bare = _init_bare(tmp_path / "bobiverse.git")
    assert rcs.git_refs_heads_writable(bare) is True