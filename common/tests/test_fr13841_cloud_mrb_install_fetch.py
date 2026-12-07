"""FR #13841: cloud MRB seats avoid install FETCH_HEAD via job base + fetch rebound."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import ear_cloud_workers as ecw
import repo_clone_store as rcs


def test_ensure_cloud_seat_job_worktree_base_sets_env():
    install = Path(__file__).resolve().parents[2] / "bob"
    env: dict[str, str] = {}
    base = rcs.ensure_cloud_seat_job_worktree_base(env, install)
    assert base
    assert "worktrees" in base.replace("\\", "/").lower()
    assert env["BOB_JOB_WORKTREE_BASE"] == base


def test_prime_cloud_seat_pins_base_before_repo_clone(tmp_path: Path, monkeypatch):
    install = tmp_path / "bob"
    (install / "config").mkdir(parents=True)
    calls: list[str] = []

    def fake_base(env, root):
        env["BOB_JOB_WORKTREE_BASE"] = r"D:\ai\worktrees"
        calls.append("base")
        return env["BOB_JOB_WORKTREE_BASE"]

    def fake_prime(env, root, **kw):
        calls.append("prime")
        assert env.get("BOB_JOB_WORKTREE_BASE")

    monkeypatch.setattr(rcs, "ensure_cloud_seat_job_worktree_base", fake_base)
    monkeypatch.setattr(rcs, "prime_bobiverse_repo_clone_env", fake_prime)
    env: dict[str, str] = {}
    ecw.prime_cloud_seat_config(env, install)
    assert calls == ["base", "prime"]


def test_fr13841_worker_skill_documents_cloud_fetch_base():
    text = (
        Path(__file__).resolve().parents[2]
        / "bob"
        / ".grok"
        / "skills"
        / "bobiverse-bob-worker"
        / "SKILL.md"
    ).read_text(encoding="utf-8")
    assert "13841" in text or "cloud seat" in text.lower()
    assert "BOB_JOB_WORKTREE_BASE" in text