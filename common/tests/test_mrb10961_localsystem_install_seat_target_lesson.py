"""MRB #10961: pin LocalSystem install seat_target markers harvest lesson."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
TIP = "<!-- harvest-tip:intake-in_a0555f0094e14bab -->"
NEEDLE = (
    "LocalSystem ear must read install config/seat_target and run/seat_target.0 "
    "not only user-bridge when NSSM pin>0"
)


def test_mrb10961_harvest_localsystem_install_seat_target_before_eof():
    text = HARVEST.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert TIP in text
    assert NEEDLE in text
    assert text.index(TIP) < eof
    assert NEEDLE in text[text.index(TIP) : text.index(NEEDLE) + len(NEEDLE)]