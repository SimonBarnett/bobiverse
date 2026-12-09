"""MRB #14163: MOVED jeeves-mcp stacked-fold lesson (intake in_ens_8f404d62b2bb)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MRB_SKILL = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"
HARVEST_SKILL = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"

TIP = "<!-- harvest-tip:intake-in_ens_8f404d62b2bb -->"
NEEDLE = (
    "After systemprofile MCP skip lands, re-merge LooksLikeAccessDenied and "
    "fatal list/register split before main"
)


def test_mrb14163_moved_jeeves_mcp_fold_lesson_contiguous():
    text = MRB_SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert text.count(TIP) == 1
    assert text.count(NEEDLE) == 1
    start = text.index(TIP)
    window = text[start : start + max(720, len(NEEDLE) + 256)]
    assert NEEDLE in window
    assert "SimonBarnett/jeeves-mcp" in window
    assert "harvest/SKILL.md" in window or "common/.grok/skills/harvest" in window


def test_mrb14163_harvest_skill_lacks_moved_jeeves_mcp_fold_tip():
    text = HARVEST_SKILL.read_text(encoding="utf-8")
    assert TIP not in text
    assert NEEDLE not in text