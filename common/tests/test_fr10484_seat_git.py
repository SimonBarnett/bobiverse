"""FR #10484: seat git env, no-output kill at 3m, stale index.lock when owner dead."""

from __future__ import annotations

import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

import seat_git as sg


def test_fr10484_seat_git_env_sets_pager_and_prompt():
    env = sg.apply_seat_git_env({})
    assert env["GIT_PAGER"] == "cat"
    assert env["GIT_TERMINAL_PROMPT"] == "0"
    merged = sg.apply_seat_git_env({"GIT_PAGER": "less", "FOO": "1"})
    assert merged["GIT_PAGER"] == "cat"
    assert merged["GIT_TERMINAL_PROMPT"] == "0"
    assert merged["FOO"] == "1"


def test_fr10484_no_output_kill_before_deadline_plus_grace():
    t0 = time.monotonic()
    with pytest.raises(sg.SeatGitNoOutputError) as ei:
        sg.run_seat_git(
            [sys.executable, "-c", "import time; time.sleep(600)"],
            no_output_deadline_s=0.15,
            grace_s=0.05,
            poll_s=0.02,
        )
    elapsed = time.monotonic() - t0
    assert elapsed < 0.35
    err = str(ei.value)
    assert "0.15" in err or "0.15s" in err.lower()
    assert "no output" in err.lower() or "no bytes" in err.lower()


def test_fr10484_produces_bytes_not_killed_for_silence():
    out = sg.run_seat_git(
        ["git", "--version"],
        no_output_deadline_s=0.2,
        grace_s=0.05,
        poll_s=0.02,
        wall_timeout_s=5.0,
    )
    assert out.returncode == 0
    assert "git version" in (out.stdout or "").lower()


def test_fr10484_clear_index_lock_when_owner_dead(tmp_path: Path):
    git_dir = tmp_path / ".git"
    git_dir.mkdir()
    lock = git_dir / "index.lock"
    lock.write_text("stale\n", encoding="ascii")
    assert sg.clear_stale_index_lock(git_dir, owner_alive=lambda: False) is True
    assert not lock.exists()


def test_fr10484_keep_index_lock_when_owner_alive(tmp_path: Path):
    git_dir = tmp_path / ".git"
    git_dir.mkdir()
    lock = git_dir / "index.lock"
    lock.write_text("live\n", encoding="ascii")
    assert sg.clear_stale_index_lock(git_dir, owner_alive=lambda: True) is False
    assert lock.is_file()