"""MRB #11323: hostile pin for harvest red-until-parent lesson (intake in_ba2fb111243947dd).

Test plan (red-until-parent): main fails until harvest tip PR #11323 merges; merge harvest
tip before expecting this pin green alongside test_mrb11318_harvest_pytest_thread_lesson_pins.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

TIP = "<!-- harvest-tip:intake-in_ba2fb111243947dd -->"
NEEDLE = "red-until-parent"


def test_mrb11323_red_until_parent_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(TIP) == 1
    start = text.index(TIP)
    assert start < eof
    window = text[start : start + max(200, len(NEEDLE) + 48)]
    assert NEEDLE in window
