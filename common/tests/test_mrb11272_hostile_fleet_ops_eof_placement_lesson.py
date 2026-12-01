"""MRB #11272: fleet-ops harvest tips and lessons stay before harvest-lessons-eof."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "bobiverse-fleet-ops" / "SKILL.md"
NEEDLE = (
    "Intake fleet-ops lessons and harvest-tip markers must sit before "
    "<!-- harvest-lessons-eof -->"
)
TIP = "<!-- harvest-tip:intake-in_3f7f835dc36a42e0 -->"


def test_mrb11272_fleet_ops_eof_placement_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert NEEDLE in text
    assert TIP in text
    eof = text.rindex("<!-- harvest-lessons-eof -->")
    assert text.strip().endswith("<!-- harvest-lessons-eof -->")
    assert text.index(NEEDLE) < eof
    assert text.index(TIP) < eof