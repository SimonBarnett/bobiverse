"""FR #14069: cloud seats fall back when C:\\ai\\worktrees is not writable."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import repo_clone_store as rcs


def test_fr14069_skips_blocked_primary_uses_data_drive(tmp_path: Path):
    install = tmp_path / "bob"
    (install / "scripts").mkdir(parents=True)
    blocked = r"C:\ai\worktrees"
    alt = str(tmp_path / "d-wt")
    env: dict[str, str] = {}

    def fake_candidates(e: dict) -> list[str]:
        return [blocked, alt]

    real_try = rcs._try_ensure_writable_dir

    def try_dir(path: str) -> bool:
        if path.replace("/", "\\").rstrip("\\").lower() == blocked.lower():
            return False
        return real_try(path)

    with (
        patch.object(rcs, "_cloud_job_worktree_base_candidates", fake_candidates),
        patch.object(rcs, "_try_ensure_writable_dir", side_effect=try_dir),
    ):
        got = rcs.ensure_cloud_seat_job_worktree_base(env, install)
    assert got == alt.replace("/", "\\")
    assert env["BOB_JOB_WORKTREE_BASE"] == got


def test_fr14069_replaces_unwritable_existing_base(tmp_path: Path):
    install = tmp_path / "bob"
    (install / "scripts").mkdir(parents=True)
    bad = str(tmp_path / "blocked")
    alt = str(tmp_path / "alt")
    env = {"BOB_JOB_WORKTREE_BASE": bad}
    real_try = rcs._try_ensure_writable_dir

    def try_dir(path: str) -> bool:
        if Path(path).resolve() == Path(bad).resolve():
            return False
        return real_try(path)

    with (
        patch.object(rcs, "_cloud_job_worktree_base_candidates", lambda e: [bad, alt]),
        patch.object(rcs, "_try_ensure_writable_dir", side_effect=try_dir),
    ):
        got = rcs.ensure_cloud_seat_job_worktree_base(env, install)
    assert got == alt.replace("/", "\\")
    assert env["BOB_JOB_WORKTREE_BASE"] == got


def test_fr14069_install_scripts_falls_back_to_bob_scripts(tmp_path: Path, monkeypatch):
    install = tmp_path / "install"
    (install / "bob" / "scripts").mkdir(parents=True)
    base = tmp_path / "wt"
    env: dict[str, str] = {}
    monkeypatch.setattr(rcs, "_cloud_job_worktree_base_candidates", lambda e: [str(base)])
    got = rcs.ensure_cloud_seat_job_worktree_base(env, install)
    assert got == str(base).replace("/", "\\")
    assert env["BOB_JOB_WORKTREE_BASE"] == got


def test_fr14069_worker_skill_mentions_cloud_worktree_base():
    text = (
        Path(__file__).resolve().parents[2]
        / "bob"
        / ".grok"
        / "skills"
        / "bobiverse-bob-worker"
        / "SKILL.md"
    ).read_text(encoding="utf-8")
    assert "14069" in text or "permission denied" in text.lower()
    assert "BOB_JOB_WORKTREE_BASE" in text