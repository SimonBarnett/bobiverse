"""FR #13697: install git fetch mutex + FETCH_HEAD contention fallback."""
from __future__ import annotations

from pathlib import Path

import install_git_fetch_lock as igfl
import repo_clone_store as rcs


def test_install_fetch_metadata_contention_fetch_head_permission():
    err = "error: cannot open .git/FETCH_HEAD: Permission denied"
    assert rcs.install_fetch_metadata_contention(err) is True


def test_install_fetch_metadata_contention_ignores_unrelated():
    assert rcs.install_fetch_metadata_contention("fatal: repository not found") is False


def test_mutex_name_stable_for_install():
    a = igfl.mutex_name_for_install(r"C:\ai\bob")
    b = igfl.mutex_name_for_install(r"C:/ai/bob")
    assert a == b
    assert a.startswith("Global\\bobiverse-install-git-fetch-")


def test_git_argv_install_fetch_detects_clone_fetch():
    ok, path = igfl.git_argv_install_fetch(["git", "-C", r"C:\ai\bob", "fetch", "origin", "main"])
    assert ok is True
    assert path == r"C:\ai\bob"


def test_rebind_clone_after_install_fetch_failure(tmp_path: Path, monkeypatch):
    install = tmp_path / "bob"
    (install / ".git" / "refs" / "heads").mkdir(parents=True)
    bridge = tmp_path / "bridge"
    bare = bridge / "repos" / "bobiverse.git"
    bare.mkdir(parents=True)
    (bare / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    (bare / "objects").mkdir()

    def fake_ensure(*_a, **_k):
        return str(bare), "", ""

    monkeypatch.setattr(rcs, "ensure_repo_clone", fake_ensure)
    stderr = "cannot open .git/FETCH_HEAD: Permission denied"
    alt, rebound = rcs.rebind_clone_after_install_fetch_failure(
        "SimonBarnett/bobiverse",
        {},
        install,
        str(install),
        stderr,
        provision=True,
    )
    assert rebound is True
    assert Path(alt) == bare