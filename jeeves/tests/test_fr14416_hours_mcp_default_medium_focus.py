"""FR #14416: chair seeds SimonBarnett/hours-mcp at medium focus with fleet defaults."""
from __future__ import annotations

from pathlib import Path

import chair_health as ch
import focus_ignore as fi

HMCP = "SimonBarnett/hours-mcp"


def test_default_medium_focus_includes_hours_mcp():
    assert HMCP in ch.DEFAULT_MEDIUM_FOCUS_REPOS


def test_ensure_seeds_hours_mcp_medium(tmp_path: Path):
    ch.ensure_default_medium_focus(tmp_path)
    doc = fi.load_focus(tmp_path)
    assert fi.repo_priority(doc, HMCP) == fi.NAMED_PRIORITY["medium"]


def test_ensure_does_not_overwrite_operator_priority_for_hours_mcp(tmp_path: Path):
    fi.handle_focus_cmd(tmp_path, f"low {HMCP}")
    ch.ensure_default_medium_focus(tmp_path)
    doc = fi.load_focus(tmp_path)
    assert fi.repo_priority(doc, HMCP) == fi.NAMED_PRIORITY["low"]


def test_discover_repos_unions_seeded_hours_mcp(tmp_path: Path):
    """FR #3146 / MRB #11303: medium defaults must feed discover_repos."""
    ch.ensure_default_medium_focus(tmp_path)
    repos = ch.discover_repos(tmp_path, {"simonbarnett"}, lambda url: [], set())
    assert any(r.lower() == HMCP.lower() for r in repos)