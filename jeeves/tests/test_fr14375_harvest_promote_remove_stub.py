"""FR #14375: harvest promote successor removes auto-merge stub bullet."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HARVEST = ROOT / "common/.grok/skills/harvest/SKILL.md"

STUB = "Walrus ircJeeves deploy FRs need hard pin + title cues with offer-gap hard-unpin"
LESSON = "When harvest promote successor merges after auto-merge stub, remove the short stub bullet"


def test_fr14375_harvest_promote_remove_stub_lesson_and_no_duplicate_stub():
    text = HARVEST.read_text(encoding="utf-8")
    assert LESSON in text
    assert STUB not in text
    assert "_REQUIRE_MACHINE_ISSUE_PINS" in text