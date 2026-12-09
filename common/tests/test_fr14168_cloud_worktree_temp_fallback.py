"""FR #14168: cloud seats use LOCALAPPDATA job-worktrees when fleet paths are ACL-blocked."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

import repo_clone_store as rcs


def test_fr14168_temp_fallback_when_all_fleet_bases_blocked(tmp_path: Path):
    install = tmp_path / "bob"
    (install / "scripts").mkdir(parents=True)
    blocked = r"C:\ai\worktrees"
    fallback = str(tmp_path / "local" / "Bobiverse" / "job-worktrees")
    env: dict[str, str] = {"LOCALAPPDATA": str(tmp_path / "local")}

    def fake_candidates(e: dict) -> list[str]:
        return [blocked]

    with (
        patch.object(rcs, "_cloud_job_worktree_base_candidates", fake_candidates),
        patch.object(rcs, "_user_temp_job_worktree_base", return_value=fallback),
        patch.object(rcs, "_try_ensure_writable_dir", side_effect=lambda p: p == fallback),
    ):
        got = rcs.ensure_writable_job_worktree_base(env, install)

    assert got == fallback.replace("/", "\\")
    assert env["BOB_JOB_WORKTREE_BASE"] == got


def test_fr14168_cloud_wrapper_uses_temp_fallback(tmp_path: Path):
    install = tmp_path / "bob"
    (install / "scripts").mkdir(parents=True)
    fb = str(tmp_path / "fb")
    env: dict[str, str] = {}

    with (
        patch.object(rcs, "_cloud_job_worktree_base_candidates", lambda e: []),
        patch.object(rcs, "_user_temp_job_worktree_base", return_value=fb),
        patch.object(rcs, "_try_ensure_writable_dir", side_effect=lambda p: p == fb),
    ):
        got = rcs.ensure_cloud_seat_job_worktree_base(env, install)

    assert got == fb.replace("/", "\\")
    assert env["BOB_JOB_WORKTREE_BASE"] == got


def test_fr14168_resolve_and_ensure_delegates_to_writable_base(tmp_path: Path, monkeypatch):
    import sys

    root = Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(root / "bob" / "scripts"))
    import bob_worker as bw

    monkeypatch.setenv("BOB_JOB_WORKTREE_BASE", "")
    monkeypatch.delenv("BOB_BRIDGE_HOME", raising=False)
    expected = str(tmp_path / "wt")

    def fake_ensure(e, install):
        e["BOB_JOB_WORKTREE_BASE"] = expected
        return expected

    monkeypatch.setattr(rcs, "ensure_writable_job_worktree_base", fake_ensure)

    got = bw.resolve_and_ensure_job_worktree_base()
    assert got == expected


def test_fr14168_user_temp_base_under_localappdata():
    env = {"LOCALAPPDATA": r"C:\Users\seat\AppData\Local"}
    got = rcs._user_temp_job_worktree_base(env)
    norm = got.replace("/", "\\").lower()
    assert r"\users\seat\appdata\local\bobiverse\job-worktrees" in norm


def test_fr14168_writable_existing_base_skips_fleet_scan(tmp_path: Path):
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
    ):
        got = rcs.ensure_writable_job_worktree_base(env, install)
    assert got == existing.replace("/", "\\")
    assert env["BOB_JOB_WORKTREE_BASE"] == got
    assert scanned["called"] is False


def test_fr14168_worker_skill_documents_temp_fallback():
    skill = (
        Path(__file__).resolve().parents[2]
        / "bob"
        / ".grok"
        / "skills"
        / "bobiverse-bob-worker"
        / "SKILL.md"
    ).read_text(encoding="utf-8")
    assert "14168" in skill or "job-worktrees" in skill
    assert "BOB_JOB_WORKTREE_BASE" in skill