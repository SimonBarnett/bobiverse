"""MRB #10644 pin: closed duplicate/twin intake → NACK before gh pr create."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"
TIP = "<!-- harvest-tip:intake-in_8c3dc9171c0d40d1 -->"
NEEDLE = "Closed duplicate/twin intake → NACK before gh pr create"


def test_mrb10644_duplicate_twin_nack_tip_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert text.count(TIP) == 1
    assert NEEDLE in text
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.index(TIP) < eof
    assert text.index(NEEDLE) < eof