"""MRB #13747: pin jeeves-mcp !build pack lesson (intake in_e384076417dc4a09)."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"
HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
TIP = "<!-- harvest-tip:intake-in_e384076417dc4a09"
NEEDLE = "pytest pins are insufficient - run allowlist/order tests before PASS"


def test_mrb13747_lesson_contiguous_in_job_mrb():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert text.count("intake-in_e384076417dc4a09") == 1
    start = text.index(TIP)
    window = text[start : start + max(500, len(NEEDLE) + 120)]
    assert NEEDLE in window
    assert "jeeves-mcp !build pack" in window
    assert "harvest-lessons-eof" in text[text.index(NEEDLE) :]


def test_mrb13747_wrong_book_harvest_absent():
    h = HARVEST.read_text(encoding="utf-8")
    assert "intake-in_e384076417dc4a09" not in h
    assert NEEDLE not in h