"""MRB #11398 pin: AIRC-HIDE-04 resolver FR preflight grep lesson before harvest-lessons-eof."""
from __future__ import annotations

from repo_layout import REPO

SKILL = REPO / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
TIP = "<!-- harvest-tip:intake-in_ens_d72488d0234e -->"
NEEDLE = (
    "Before implementing AIRC-HIDE-04 resolver FRs, grep main for "
    "Resolve-BobiverseAircServiceControlScript and test_fr11382"
)


def test_mrb11398_airc_hide_resolver_grep_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(TIP) == 1
    assert text.count(NEEDLE) == 1
    assert text.index(TIP) < eof
    assert text.index(NEEDLE) < eof
    assert TIP in text[text.index(TIP) : text.index(NEEDLE)]


def test_mrb11398_lesson_cited_fr11382_module_exists():
    """Lesson tells seats to grep test_fr11382 alongside the resolver symbol."""
    path = REPO / "common" / "tests" / "test_fr11382_resolve_airc_control_flat_scripts.py"
    assert path.is_file()
    body = path.read_text(encoding="utf-8")
    assert "Resolve-BobiverseAircServiceControlScript" in body