# -*- coding: utf-8 -*-
"""MRB #14130 hostile: no git repo means not tip-fresh (sync must run)."""
from __future__ import annotations

from pathlib import Path

from repo_layout import REPO

INVOKE = REPO / "jeeves" / "scripts" / "Invoke-JeevesMonitorCheck.ps1"
MON = REPO / "jeeves" / "tools" / "monitor"

import sys

sys.path.insert(0, str(MON))

import monitor_tip_sync as mts  # noqa: E402


def test_mrb14130_invoke_tip_fresh_refuses_without_resolvable_repo():
    block = INVOKE.read_text(encoding="utf-8-sig").replace("\r\n", "\n")
    start = block.index("function Test-BobMonitorTipFresh")
    end = block.index("\nif ($syncMon)", start)
    body = block[start:end]
    assert "Resolve-BobiverseGitRepo" in body
    assert "if (-not $repo) { return $false }" in body


def test_mrb14130_monitor_tree_behind_none_when_repo_unset(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(mts, "resolve_bobiverse_git_repo", lambda: None)
    assert mts.monitor_tree_behind(tmp_path, None) is None