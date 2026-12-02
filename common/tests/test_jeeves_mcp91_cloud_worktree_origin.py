"""jeeves-mcp #91: cloud agent worktrees must not inherit bobiverse origin."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path
from unittest import mock

import ear_cloud_workers as ecw

_GIT_ENV = {
    **os.environ,
    "GIT_AUTHOR_NAME": "t",
    "GIT_AUTHOR_EMAIL": "t@t",
    "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@t",
}


def _git(*args: str, cwd: Path) -> None:
    subprocess.run(list(args), cwd=cwd, check=True, capture_output=True, env=_GIT_ENV)


def _init_bare(url: str, path: Path) -> None:
    path.mkdir(parents=True)
    _git("git", "init", "--bare", cwd=path)
    subprocess.run(
        ["git", "-C", str(path), "remote", "add", "origin", url],
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "-C", str(path), "symbolic-ref", "HEAD", "refs/heads/main"],
        check=True,
        capture_output=True,
    )


def _init_checkout(path: Path, origin_url: str) -> None:
    path.mkdir(parents=True)
    _git("git", "init", cwd=path)
    subprocess.run(
        ["git", "-C", str(path), "remote", "add", "origin", origin_url],
        check=True,
        capture_output=True,
    )
    _git("git", "commit", "--allow-empty", "-m", "seed", cwd=path)
    subprocess.run(
        ["git", "-C", str(path), "branch", "-M", "main"],
        check=True,
        capture_output=True,
    )


def test_normalize_github_remote_accepts_ssh_and_suffix():
    assert (
        ecw._normalize_github_remote("git@github.com:SimonBarnett/jeeves-mcp.git")
        == "https://github.com/simonbarnett/jeeves-mcp"
    )


def test_workspace_for_repo_skips_bobiverse_origin_for_jeeves_mcp(tmp_path: Path):
    ai = tmp_path / "ai"
    bob = ai / "bob"
    wrong = ai / "jeeves-mcp"
    bridge = tmp_path / "bridge"
    bare = bridge / "repos" / "jeeves-mcp.git"
    _init_checkout(bob, "https://github.com/SimonBarnett/bobiverse.git")
    _init_checkout(wrong, "https://github.com/SimonBarnett/bobiverse.git")
    _init_bare("https://github.com/SimonBarnett/jeeves-mcp.git", bare)

    env = {
        "BOB_AI_ROOT": str(ai),
        "BOB_BRIDGE_HOME": str(bridge),
    }
    got = ecw.workspace_for_repo(
        "SimonBarnett/jeeves-mcp",
        install_root=bob,
        env=env,
    )
    assert got.replace("\\", "/").endswith("jeeves-mcp.git")
    assert ecw.origin_matches_job_repo(got, "SimonBarnett/jeeves-mcp")


def test_workspace_for_repo_still_uses_bob_install_for_bobiverse(tmp_path: Path):
    bob = tmp_path / "bob"
    _init_checkout(bob, "https://github.com/SimonBarnett/bobiverse.git")
    assert (
        ecw.workspace_for_repo("SimonBarnett/bobiverse", install_root=bob)
        == str(bob)
    )


def test_cloud_worktrees_parent_uses_ai_root_not_bare_parent(tmp_path: Path):
    ai = tmp_path / "ai"
    bare = tmp_path / "bridge" / "repos" / "jeeves-mcp.git"
    bare.mkdir(parents=True)
    install = ai / "bob"
    install.mkdir(parents=True)
    assert ecw._cloud_worktrees_parent(bare, install) == ai / "cloud-worktrees"


def test_prepare_seat_workspace_uses_install_parent_cloud_worktrees(tmp_path: Path):
    ai = tmp_path / "ai"
    bob = ai / "bob"
    product = ai / "jeeves-mcp"
    _init_checkout(bob, "https://github.com/SimonBarnett/bobiverse.git")
    _init_checkout(product, "https://github.com/SimonBarnett/jeeves-mcp.git")
    subprocess.run(
        ["git", "-C", str(product), "update-ref", "refs/remotes/origin/main", "HEAD"],
        check=True,
        capture_output=True,
    )

    with mock.patch.object(ecw, "write_skill_dag_mcp", return_value=None):
        out = ecw.prepare_seat_workspace(
            str(product),
            "flamingo-cloud2",
            "91",
            install_root=bob,
        )

    dest = ai / "cloud-worktrees" / "flamingo-cloud2-91"
    assert (dest / ".git").exists() or out == str(dest)
    assert out.replace("\\", "/").endswith("flamingo-cloud2-91")


def test_provision_repo_clone_used_when_only_bobiverse_leaf_exists(tmp_path: Path, monkeypatch):
    bob = tmp_path / "bob"
    _init_checkout(bob, "https://github.com/SimonBarnett/bobiverse.git")
    bare = tmp_path / "bridge" / "repos" / "jeeves-mcp.git"
    _init_bare("https://github.com/SimonBarnett/jeeves-mcp.git", bare)

    def _fake_provision(repo: str, env=None):
        return str(bare), "", ""

    import repo_clone_store as rcs

    monkeypatch.setattr(rcs, "provision_repo_clone", _fake_provision)
    got = ecw.workspace_for_repo(
        "SimonBarnett/jeeves-mcp",
        install_root=bob,
        env={"BOB_BRIDGE_HOME": str(tmp_path / "bridge")},
    )
    assert got.replace("\\", "/").endswith("jeeves-mcp.git")