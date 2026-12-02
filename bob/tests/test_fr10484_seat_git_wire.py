"""FR #10484: worker and finish paths wire seat git env and run_seat_git."""

from __future__ import annotations

from pathlib import Path

import bob_worker as bw


def test_fr10484_prepare_seat_child_env_stamps_git_pager():
    env = bw.prepare_seat_child_env({})
    assert env.get("GIT_PAGER") == "cat"
    assert env.get("GIT_TERMINAL_PROMPT") == "0"


def test_fr10484_opencode_git_run_uses_seat_git():
    src = Path(bw.__file__).read_text(encoding="utf-8")
    assert "from seat_git import run_seat_git" in src
    assert "opencode_finish_progress_snapshot" in src


def test_fr10484_opencode_contract_git_run_uses_seat_git():
    import opencode_seat_contract as osc

    src = Path(osc.__file__).read_text(encoding="utf-8")
    assert "from seat_git import run_seat_git" in src
    assert "run_seat_git" in src
    assert "#10484" in src