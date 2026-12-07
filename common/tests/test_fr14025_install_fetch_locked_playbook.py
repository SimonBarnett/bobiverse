"""FR #14025: install-root git fetch blocked (SYSTEM holds .git) seat clone playbook."""

from __future__ import annotations

from pathlib import Path

from repo_layout import ROOT

import job_install_clone_playbook as playbook

COMMON = ROOT / "common" / "scripts" / "Bobiverse-Common.ps1"
FLEET_OPS = ROOT / "common" / ".grok" / "skills" / "bobiverse-fleet-ops" / "SKILL.md"
JOB_FR = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-job-fr" / "SKILL.md"
JOB_MRB = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"
WORKER_SKILL = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-worker" / "SKILL.md"
DOC = ROOT / "bob" / "docs" / "opencode-windows-readiness.md"


def test_fr14025_detects_fetch_head_permission_denied():
    err = "error: cannot open '.git/FETCH_HEAD': Permission denied"
    assert playbook.is_install_fetch_permission_denied(err)
    assert playbook.is_install_fetch_permission_denied(
        "fatal: unable to create '.git/index.lock' during fetch_head update"
    )
    assert not playbook.is_install_fetch_permission_denied("error: RPC failed")


def test_fr14025_clone_paths_match_repo_clone_store_layout():
    base = r"D:\ai\worktrees"
    bare = playbook.suggest_job_bare_clone_path(base, "SimonBarnett/bobiverse")
    assert bare.replace("\\", "/").endswith("bobiverse/bobiverse.git")
    store = playbook.suggest_job_repo_clone_store(base, "SimonBarnett/bobiverse")
    assert store.endswith(r"_repo-clones\bobiverse") or store.replace("\\", "/").endswith(
        "_repo-clones/bobiverse"
    )


def test_fr14025_playbook_mentions_env_vars():
    lines = playbook.seat_clone_playbook_lines(r"C:\ai\bob", r"D:\ai\worktrees")
    joined = "\n".join(lines)
    assert "BOB_JOB_WORKTREE_BASE" in joined
    assert "BOB_REPO_CLONE_bobiverse" in joined
    assert "git clone --bare" in joined.lower() or "gh repo clone" in joined.lower()


def test_fr14025_common_exposes_job_clone_helpers():
    text = COMMON.read_text(encoding="utf-8-sig")
    assert "function Get-BobiverseJobRepoClonePath" in text
    assert "function Get-BobiverseJobBareClonePath" in text
    assert "FR #14025" in text


def test_fr14025_fleet_ops_known_failure_row():
    text = FLEET_OPS.read_text(encoding="utf-8")
    assert "FR #14025" in text
    assert "FETCH_HEAD" in text or "fetch blocked" in text.lower()


def test_fr14025_job_skills_document_fetch_blocked():
    fr = JOB_FR.read_text(encoding="utf-8")
    mrb = JOB_MRB.read_text(encoding="utf-8")
    assert "FR #14025" in fr or "FETCH_HEAD" in fr
    assert "FETCH_HEAD" in mrb or "bobiverse.git" in mrb


def test_fr14025_worker_and_doc_reference_playbook():
    text = WORKER_SKILL.read_text(encoding="utf-8")
    assert "FR #14025" in text or "job_install_clone_playbook" in text
    doc = DOC.read_text(encoding="utf-8")
    assert "14025" in doc or "job_install_clone_playbook" in doc