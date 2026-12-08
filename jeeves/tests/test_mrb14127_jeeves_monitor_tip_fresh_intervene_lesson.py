"""MRB #14127: pin tip-fresh vs intervene_blocked_fr_row lesson in jeeves-monitor skill."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "jeeves" / ".grok" / "skills" / "bobiverse-jeeves-monitor" / "SKILL.md"
TIP = "<!-- harvest-tip:intake-in_ens_6bf6db3d928f -->"
NEEDLE = "intervene_blocked_fr_row"


def test_mrb14127_monitor_skill_carries_tip_fresh_intervene_lesson():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert text.count(TIP) == 1
    start = text.index(TIP)
    window = text[start : start + 700]
    assert NEEDLE in window
    assert "Tip-fresh is not origin/main" in window