"""MRB #13783: pin priority-mcp !build recipe lesson (intake in_ens_ed36fb620649)."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "common" / ".grok" / "skills" / "harvest-priority-skills" / "SKILL.md"
HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
TIP = "<!-- harvest-tip:intake-in_ens_ed36fb620649"
NEEDLE = "Pack-PriorityAgentRelease.ps1"
WRONG_BOOK = "launcher suite only --- no bob/jeeves/airc MSI artifacts"


def test_mrb13783_lesson_contiguous_in_priority_skills_book():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert text.count("intake-in_ens_ed36fb620649") == 1
    start = text.index(TIP)
    eof = text.index("<!-- harvest-lessons-eof -->")
    window = text[start:eof]
    assert NEEDLE in window
    assert "machine flamingo" in window
    assert WRONG_BOOK in window
    assert window.count("\n- ") >= 1


def test_mrb13783_wrong_book_harvest_absent():
    h = HARVEST.read_text(encoding="utf-8")
    assert "intake-in_ens_ed36fb620649" not in h
    assert NEEDLE not in h