"""MRB #11040 pin: fuel-hold clicked-seat restore lesson stays before harvest-lessons-eof."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"
TIP = "<!-- harvest-tip:intake-in_04fb4794a48548ec -->"
NEEDLE = (
    "Under fuel-hold only, pass SeatNick into Get-BobTrayAutoSeatStartBlockReason "
    "for restore-after-recycle when clicked-seats.txt has the nick; empty-online "
    "still blocks all auto restore paths."
)


def test_mrb11040_fuel_hold_clicked_restore_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert TIP in text
    assert text.count(NEEDLE) == 1
    assert text.index(TIP) < eof
    assert text.index(NEEDLE) < eof
    assert "intake-in_e97550ec5ab54cb2" not in text