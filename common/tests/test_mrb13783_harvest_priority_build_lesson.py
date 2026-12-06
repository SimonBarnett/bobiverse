"""MRB #13783/#13785: harvest-priority-skills !build lesson + frontmatter pins."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "common" / ".grok" / "skills" / "harvest-priority-skills" / "SKILL.md"
HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
TIP = "<!-- harvest-tip:intake-in_ens_ed36fb620649"
NEEDLE = "Pack-PriorityAgentRelease.ps1"
WRONG_BOOK = "launcher suite only --- no bob/jeeves/airc MSI artifacts"


def test_mrb13783_priority_mcp_build_lesson_contiguous():
    text = SKILL.read_text(encoding="utf-8")
    needle = (
        "!build for priority-mcp needs .bobiverse/build.yml with machine flamingo, "
        "pack script scripts/Pack-PriorityAgentRelease.ps1, launcher suite only --- "
        "no bob/jeeves/airc MSI artifacts"
    )
    assert needle in text
    assert "name: harvest-priority-skills" in text
    assert "<!-- harvest-tip:intake-in_ens_ed36fb620649 -->" in text


def test_mrb13785_harvest_priority_skills_frontmatter_depends():
    text = SKILL.read_text(encoding="utf-8")
    assert text.endswith("\n")
    assert "depends_on:\n  - harvest-agent-skills" in text
    assert "Foundation: `harvest-agent-skills` (honesty box)" in text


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