"""MRB #11878 hostile: pin twin harvest-agent-skills intake receipt routing tip."""
from __future__ import annotations

from pathlib import Path

from repo_layout import ROOT

HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
ANCHOR = "harvest-tip:intake-in_af73c2b9d1b84758"
NEEDLE = (
    "When two intake receipts land the same harvest-agent-skills bullet, "
    "MRB FAIL-supersedes the later DIRTY tip"
)


def test_mrb11878_hostile_harvest_twin_intake_lesson_before_eof():
    text = HARVEST.read_text(encoding="utf-8")
    assert NEEDLE in text
    assert ANCHOR in text
    raw = HARVEST.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    idx = text.index(NEEDLE)
    assert text.index(ANCHOR) < idx < text.index("<!-- harvest-lessons-eof -->")
    assert "owning skill book" in text[idx : idx + 220]