"""MRB #11735: pin harvest lesson in_ens_2254c7c2c788 (FR #11703 LocalOnly hover)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HARVEST_SKILL = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"

TIP_LOCALONLY = "<!-- harvest-tip:intake-in_ens_2254c7c2c788 -->"
NEEDLE_LOCALONLY = (
    "LocalOnly engine hover: empty hoverPcentRows and guard PcentRows loop in "
    "Get-BobCursorPoolsForTray before Save-BobCursorPool"
)


def test_mrb11735_harvest_localonly_hover_lesson_contiguous():
    text = HARVEST_SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert text.count(TIP_LOCALONLY) == 1
    assert text.count(NEEDLE_LOCALONLY) == 1
    start = text.index(TIP_LOCALONLY)
    window = text[start : start + max(400, len(NEEDLE_LOCALONLY) + 64)]
    assert "hoverPcentRows" in window
    assert "Save-BobCursorPool" in window