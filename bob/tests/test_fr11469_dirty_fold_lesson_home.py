"""FR #11469: in_4597d42f Ear-copilot DIRTY fold lesson homes in bobiverse-bob-job-mrb, not harvest."""
from __future__ import annotations

from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
HARVEST = REPO / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
MRB = REPO / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"

ANCHOR = "<!-- harvest-tip:intake-in_4597d42f818f4bae -->"
LESSON = (
    "Ear copilot: fold when DIRTY after sibling merges land on same branch before PASS push"
)
FORBIDDEN_BEFORE_EOF = (
    "fold when DIRTY after sibling merges land on same branch before PASS push"
)


def test_fr11469_harvest_forbids_mrb_playbook_before_eof():
    text = HARVEST.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert ANCHOR not in text[:eof]
    assert FORBIDDEN_BEFORE_EOF not in text[:eof]


def test_fr11469_mrb_harvested_section_has_dirty_fold_lesson():
    text = MRB.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    section = text[text.index("## Harvested lessons") :]
    assert ANCHOR in section
    pos = section.index(ANCHOR)
    window = section[pos : pos + 200]
    assert LESSON in window