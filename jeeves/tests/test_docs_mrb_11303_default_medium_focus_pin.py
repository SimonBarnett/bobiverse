"""MRB #11303 hostile pin: seeded medium focus feeds discover_repos (FR #3146 + #11302)."""
from __future__ import annotations

from pathlib import Path

import chair_health as ch

SV = "SimonBarnett/skills-visionary"


def test_discover_repos_unions_seeded_medium_defaults(tmp_path: Path):
    ch.ensure_default_medium_focus(tmp_path)
    owners = {"simonbarnett"}
    repos = ch.discover_repos(tmp_path, owners, lambda url: [], set())
    assert any(r.lower() == SV.lower() for r in repos)


def test_focus_present_expected_fallbacks_include_fr11302_defaults():
    from focus_present import EXPECTED_FALLBACKS

    low = {r.lower() for r in EXPECTED_FALLBACKS}
    assert "simonbarnett/skills-visionary" in low
    assert "simonbarnett/jeeves-mcp" in low
    assert "simonbarnett/plan-mcp" in low