"""MRB #14410: hostile pins for FR #14405 focus MERGEABLE MRB heal."""

from __future__ import annotations

import inspect
from pathlib import Path

import chair_health as ch
import gitclaim


def test_mrb14410_default_resync_includes_jeeves_mcp():
    assert "SimonBarnett/jeeves-mcp" in ch.DEFAULT_RESYNC_REPOS


def test_mrb14410_resync_heal_prefers_live_pull_snapshot_over_catalog():
    src = inspect.getsource(gitclaim.resync_from_github)
    assert "focus_pull_heal" in src
    assert "if frepo in focus_pull_heal:" in src
    assert "focus_pull_heal.get(frepo) or focus_catalog_pulls" not in src


def test_mrb14410_dual_304_invalidate_documented_in_gitclaim():
    root = Path(__file__).resolve().parents[2]
    text = (root / "common" / "scripts" / "gitclaim.py").read_text(encoding="utf-8")
    assert "FR #14405" in text
    assert "invalidate_repo_list_etags" in text