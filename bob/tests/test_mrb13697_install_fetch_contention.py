"""Hostile pin: FR #13697 install fetch serialization and clone rebound."""
from __future__ import annotations

from pathlib import Path


def test_fr13697_common_ps1_declares_install_fetch_mutex():
    text = (
        Path(__file__).resolve().parents[2]
        / "common"
        / "scripts"
        / "Bobiverse-Common.ps1"
    ).read_text(encoding="utf-8")
    assert "Get-BobiverseInstallGitFetchMutexName" in text
    assert "FR #13697" in text
    assert "install-git-fetch-" in text


def test_fr13697_seat_git_uses_install_fetch_lock():
    text = (Path(__file__).resolve().parents[2] / "common" / "scripts" / "seat_git.py").read_text(
        encoding="utf-8"
    )
    assert "install_git_fetch_lock" in text
    assert "acquire_install_git_fetch" in text


def test_fr13697_opencode_rebind_on_fetch_failure():
    text = (
        Path(__file__).resolve().parents[1] / "scripts" / "opencode_seat_contract.py"
    ).read_text(encoding="utf-8")
    chunk = text.split("def create_job_worktree(")[1].split("\ndef ", 1)[0]
    assert "rebind_clone_after_install_fetch_failure" in chunk
    assert "install_fetch_metadata_contention" in text


def test_fr13697_mutex_key_matches_powershell_safe_directory():
    igfl = (
        Path(__file__).resolve().parents[2]
        / "common"
        / "scripts"
        / "install_git_fetch_lock.py"
    ).read_text(encoding="utf-8")
    assert "_install_root_mutex_key" in igfl
    assert "replace(\"\\\\\", \"/\")" in igfl