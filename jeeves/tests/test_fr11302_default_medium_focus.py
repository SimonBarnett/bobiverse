"""FR #11302: chair seeds SimonBarnett/skills-visionary at medium focus with fleet defaults."""
from __future__ import annotations

from pathlib import Path

import chair_health as ch
import focus_ignore as fi
from repo_layout import ROOT

SV = "SimonBarnett/skills-visionary"
JMCP = "SimonBarnett/jeeves-mcp"
PMCP = "SimonBarnett/priority-mcp"
PLANMCP = "SimonBarnett/plan-mcp"


def test_default_medium_focus_includes_skills_visionary():
    assert SV in ch.DEFAULT_MEDIUM_FOCUS_REPOS
    assert PMCP in ch.DEFAULT_MEDIUM_FOCUS_REPOS
    assert JMCP in ch.DEFAULT_MEDIUM_FOCUS_REPOS
    assert PLANMCP in ch.DEFAULT_MEDIUM_FOCUS_REPOS


def test_ensure_seeds_missing_medium_repos(tmp_path: Path):
    ch.ensure_default_medium_focus(tmp_path)
    doc = fi.load_focus(tmp_path)
    for repo in (SV, JMCP, PMCP, PLANMCP):
        assert fi.repo_priority(doc, repo) == fi.NAMED_PRIORITY["medium"]


def test_ensure_does_not_overwrite_operator_low(tmp_path: Path):
    fi.handle_focus_cmd(tmp_path, f"low {SV}")
    ch.ensure_default_medium_focus(tmp_path)
    doc = fi.load_focus(tmp_path)
    assert fi.repo_priority(doc, SV) == fi.NAMED_PRIORITY["low"]
    assert fi.repo_priority(doc, JMCP) == fi.NAMED_PRIORITY["medium"]


def test_ensure_merges_skills_visionary_into_existing_medium_set(tmp_path: Path):
    fi.handle_focus_cmd(tmp_path, f"medium {PMCP}")
    fi.handle_focus_cmd(tmp_path, f"medium {JMCP}")
    ch.ensure_default_medium_focus(tmp_path)
    doc = fi.load_focus(tmp_path)
    assert fi.repo_priority(doc, SV) == fi.NAMED_PRIORITY["medium"]
    assert fi.repo_priority(doc, PMCP) == fi.NAMED_PRIORITY["medium"]


def test_chair_jobs_seeds_both_homes(tmp_path: Path):
    chair = tmp_path / "chair"
    digest = tmp_path / "digest"
    chair.mkdir()
    digest.mkdir()
    ch.ChairJobs(
        chair,
        digest,
        log=lambda s: None,
        announce=lambda s: None,
        http=lambda *a, **k: 200,
        token_loader=lambda: ("", "none"),
        clock=lambda: 0.0,
        sleep=lambda s: None,
        spawn=False,
    )
    for home in (chair, digest):
        doc = fi.load_focus(home)
        assert fi.repo_priority(doc, SV) == fi.NAMED_PRIORITY["medium"]


def test_install_jeeves_mentions_fr11302_seed():
    inst = ROOT / "jeeves" / "scripts" / "Install-Jeeves.ps1"
    if not inst.is_file():
        inst = ROOT / "scripts" / "Install-Jeeves.ps1"
    text = inst.read_text(encoding="utf-8")
    assert "11302" in text
    assert "ensure_default_medium_focus" in text