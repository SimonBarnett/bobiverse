"""MRB #10544 pin: operator-decision FR harvest tip (intake in_8167201298c0486e)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"
NEEDLE = (
    "Operator-decision FRs: stamp needs-human, comment decision forks, "
    "GIVEUP needs_human; never Closes without human"
)
TIP = "<!-- harvest-tip:intake-in_8167201298c0486e -->"


def test_mrb10544_operator_decision_fr_tip_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert NEEDLE in text
    assert TIP in text
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.index(NEEDLE) < eof
    assert text.index(TIP) < text.index(NEEDLE)