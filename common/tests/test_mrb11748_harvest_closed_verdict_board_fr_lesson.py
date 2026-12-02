"""MRB #11748: pin closed verdict board FR lesson (intake in_ac7b2a95a5f34d8a)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HARVEST_SKILL = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"

TIP = "<!-- harvest-tip:intake-in_ac7b2a95a5f34d8a -->"
NEEDLE = (
    "When chair offers a closed verdict board FR, check merged PR before re-implement; "
    "stamp closed rows on resync is the fix"
)


def test_mrb11748_closed_verdict_board_fr_lesson_contiguous():
    text = HARVEST_SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert text.count(TIP) == 1
    assert text.count(NEEDLE) == 1
    start = text.index(TIP)
    window = text[start : start + max(400, len(NEEDLE) + 64)]
    assert NEEDLE in window