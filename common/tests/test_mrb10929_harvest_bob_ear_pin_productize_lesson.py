"""MRB #10929: pin flamingo BobEarPinEnforce productize harvest lesson."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
TIP = "<!-- harvest-tip:intake-in_ens_784efe02f6a6 -->"
NEEDLE = (
    "When ops registers BobEarPinEnforce on flamingo, productize Enforce-BobEarPin "
    "+ Register task and retire the hand-rolled schtask after #10601 guards land."
)


def test_mrb10929_harvest_bob_ear_pin_productize_before_eof():
    text = HARVEST.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert TIP in text
    assert NEEDLE in text
    assert text.index(TIP) < eof
    window = text[text.index(TIP) : text.index(TIP) + len(TIP) + len(NEEDLE) + 8]
    assert NEEDLE in window
    assert "<<<<<<<" not in text
    assert ">>>>>>>" not in text