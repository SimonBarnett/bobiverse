"""MRB #10808 pin: harvest intake bullet for _bridge_file_seat_target_detail guard."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"
TIP = "<!-- harvest-tip:intake-in_ens_9df84ca8b59e -->"
NEEDLE = (
    "When cloud_seats_suppressed already honours env pin, still guard "
    "_bridge_file_seat_target_detail so guard-order regressions cannot "
    "resurrect seat_target=0 kills."
)


def test_mrb10808_bridge_file_guard_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert TIP in text
    assert NEEDLE in text
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.index(TIP) < eof
    assert text.index(NEEDLE) < eof