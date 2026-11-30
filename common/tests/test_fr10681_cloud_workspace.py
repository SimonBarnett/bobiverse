"""Cloud seats must not launch Cursor in an empty directory (issue #10681)."""
from __future__ import annotations

from pathlib import Path

import ear_cloud_workers as ecw
import pytest


def test_install_root_with_git_is_the_workspace(tmp_path: Path):
    repo = tmp_path / "bob"
    (repo / ".git").mkdir(parents=True)
    assert ecw.workspace_for_repo("SimonBarnett/bobiverse", install_root=repo) == str(repo)


def test_missing_checkout_is_empty(tmp_path: Path):
    assert ecw.workspace_for_repo("SimonBarnett/no-such-repo-zz10681", install_root=tmp_path) == ""


def test_cursor_argv_refuses_empty_workspace(tmp_path: Path):
    with pytest.raises(ValueError, match="workspace is empty"):
        ecw.cursor_worker_argv("agent.cmd", "", "prompt", tmp_path)
