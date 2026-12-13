"""FR #14405: common-service pins for focus MRB heal (jeeves tests own behaviour)."""

from __future__ import annotations

import inspect

import chair_health as ch
import gitclaim


def test_fr14405_default_resync_includes_jeeves_mcp():
    assert "SimonBarnett/jeeves-mcp" in ch.DEFAULT_RESYNC_REPOS


def test_fr14405_heal_uses_authoritative_pull_snapshot_not_or_catalog():
    src = inspect.getsource(gitclaim.resync_from_github)
    assert "if frepo in focus_pull_heal:" in src
    assert "focus_pull_heal.get(frepo) or focus_catalog_pulls" not in src