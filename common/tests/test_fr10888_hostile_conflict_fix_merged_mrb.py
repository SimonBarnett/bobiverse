"""FR #10888: conflict-fix MRB when PR already merged lives in bobiverse-bob-job-mrb."""
from __future__ import annotations

from repo_layout import REPO

SKILL = REPO / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"
HARVEST_AGENT = REPO / "common" / ".grok" / "skills" / "harvest-agent-skills" / "SKILL.md"
INTAKE = "in_f0488e4435b04221"
NEEDLE = "Conflict-fix MRB when PR already merged"


def test_fr10888_conflict_fix_mrb_lesson_contiguous_in_harvested():
    raw = SKILL.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8")
    prior = "MRB on already-merged PR: hostile pin run local-only"
    start = text.index(prior)
    window = text[start : start + 1600]
    assert NEEDLE in window
    assert INTAKE in window
    assert "scoped-prepare" in window
    assert "fix-head" in window
    assert "DONE PASS" in window
    assert window.index(prior) < window.index(NEEDLE)


def test_fr10888_not_second_copy_harvest_agent_skills():
    h = HARVEST_AGENT.read_text(encoding="utf-8")
    assert NEEDLE not in h