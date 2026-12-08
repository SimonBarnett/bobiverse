"""MRB #14127: harvest honesty-box must not carry jeeves-monitor tip-fresh lesson."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
TIP = "<!-- harvest-tip:intake-in_ens_6bf6db3d928f -->"


def test_mrb14127_harvest_skill_lacks_tip_fresh_intervene_tip():
    text = HARVEST.read_text(encoding="utf-8")
    assert TIP not in text
    assert "Tip-fresh is not origin/main" not in text