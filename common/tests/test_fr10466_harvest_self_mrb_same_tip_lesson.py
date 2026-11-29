"""FR #10466: DONE FR then self-MRB on same PR tip — GIVEUP for another seat."""
from __future__ import annotations

from pathlib import Path


def test_fr10466_lesson_pinned_in_harvest_skill():
    skill = Path(__file__).resolve().parents[1] / ".grok" / "skills" / "harvest" / "SKILL.md"
    text = skill.read_text(encoding="utf-8")
    assert "in_ens_a6407acf78ec" in text
    assert "After DONE FR on the same tip" in text
    assert "GIVEUP MRB" in text