"""FR #14139: cloud seats rebound worktree add off the fleet install when refs lock."""

from __future__ import annotations

import subprocess
from pathlib import Path
from unittest.mock import patch

import repo_clone_store as rcs

REPO = Path(__file__).resolve().parents[2]


def test_install_git_metadata_contention_refs_heads():
    err = "fatal: unable to append to '.git/refs/heads/fr-14136': Permission denied"
    assert rcs.install_git_metadata_contention(err) is True


def test_install_git_metadata_contention_index_lock():
    err = "error: Unable to create 'C:/ai/bob/.git/index.lock': Permission denied"
    assert rcs.install_git_metadata_contention(err) is True


def test_resolve_skips_install_when_job_base_set(tmp_path: Path):
    install = tmp_path / "bob"
    install.mkdir()
    (install / ".git" / "refs" / "heads").mkdir(parents=True)
    (install / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    (install / ".git" / "objects").mkdir()
    env = {"BOB_JOB_WORKTREE_BASE": str(tmp_path / "wt")}
    found = rcs.resolve_repo_clone("SimonBarnett/bobiverse", env, install_root=str(install))
    assert found == ""


def test_rebind_worktree_stderr_pins_env(tmp_path: Path, monkeypatch):
    install = tmp_path / "bob"
    (install / ".git" / "refs" / "heads").mkdir(parents=True)
    bare = tmp_path / "wt" / "bobiverse" / "bobiverse.git"
    bare.mkdir(parents=True)
    (bare / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    (bare / "objects").mkdir()
    env: dict[str, str] = {}

    def fake_ensure(*_a, **_k):
        return str(bare), "", ""

    monkeypatch.setattr(rcs, "ensure_repo_clone", fake_ensure)
    stderr = "unable to append to '.git/refs/heads/fr-14139': Permission denied"
    alt, rebound = rcs.rebind_clone_after_install_fetch_failure(
        "SimonBarnett/bobiverse",
        env,
        install,
        str(install),
        stderr,
        provision=True,
    )
    assert rebound is True
    assert alt == str(bare)
    assert env["BOB_REPO_CLONE_bobiverse"] == str(bare)


def test_create_job_worktree_rebounds_after_install_worktree_add(tmp_path: Path, monkeypatch):
    import opencode_seat_contract as c

    install = tmp_path / "bob"
    (install / ".git" / "refs" / "heads").mkdir(parents=True)
    bare = tmp_path / "clone.git"
    bare.mkdir()
    (bare / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    (bare / "objects").mkdir()
    job = tmp_path / "jobs" / "fr-14139"
    key = "FR SimonBarnett/bobiverse#14139"
    calls: list[str] = []

    def fake_git(args, **kwargs):
        line = " ".join(str(a) for a in args)
        calls.append(line)
        out = subprocess.CompletedProcess(args, 0, "abc1234\n", "")
        if "worktree add" in line and str(install) in line:
            out = subprocess.CompletedProcess(
                args,
                1,
                "",
                "fatal: unable to append to '.git/refs/heads/fr-14139': Permission denied",
            )
        elif "worktree add" in line and str(bare) in line:
            job.mkdir(parents=True, exist_ok=True)
        return out

    def fake_rebind(*_a, **_k):
        return str(bare), True

    monkeypatch.setattr(rcs, "rebind_clone_after_install_fetch_failure", fake_rebind)
    monkeypatch.setattr(c, "_branch_exists", lambda *a, **k: False)
    monkeypatch.setattr(c, "_rev_parse_oid", lambda *a, **k: "abc1234")
    monkeypatch.setattr(c, "_git_run", lambda run, args, timeout=60: fake_git(args))
    monkeypatch.setenv("BOB_INSTALL_ROOT", str(install))
    ok, err, _detail = c.create_job_worktree(
        str(job),
        key,
        clone_root=str(install),
        run=fake_git,
        install_root=str(install),
    )
    assert ok is True
    assert err == ""
    assert job.is_dir()
    assert any("clone.git" in call and "worktree add" in call for call in calls)


def test_worker_skill_mentions_fr14139():
    skill = (
        REPO / "bob" / ".grok" / "skills" / "bobiverse-bob-worker" / "SKILL.md"
    ).read_text(encoding="utf-8")
    assert "14139" in skill or "refs/heads" in skill