"""MRB #10615 pin: behind-main harvest tip fold playbook."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"
NEEDLE = (
    "Behind-main harvest tips: fold main, keep main 7cc709 agent.cmd bullet, "
    "drop stale short credential bullet, hostile-pin 932455 flamingo digest path before merge."
)
TIP = "<!-- harvest-tip:intake-in_72c03f72ba53483e -->"


def test_mrb10615_behind_main_harvest_tip_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert NEEDLE in text
    assert TIP in text
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.index(NEEDLE) < eof