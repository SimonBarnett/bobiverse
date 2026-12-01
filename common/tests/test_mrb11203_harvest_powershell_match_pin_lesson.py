"""MRB #11203: PowerShell -match hostile pin lesson before harvest-lessons-eof."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"
TIP = "<!-- harvest-tip:intake-in_c165dcd1a7a04446 -->"
NEEDLE = (
    "Pin PowerShell -match needles with literal substring in, not Python re with [^)]"
)


def test_mrb11203_harvest_powershell_match_pin_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert TIP in text
    assert text.count(TIP) == 1
    assert NEEDLE in text
    assert text.count(NEEDLE) == 1
    start = text.index(TIP)
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert start < eof
    assert NEEDLE in text[start : start + 220]
    assert not text.startswith("\ufeff")
