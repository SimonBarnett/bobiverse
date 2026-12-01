"""MRB #11608: pin four harvest tips merged from session in_ens_db2d0400da4c."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

TIPS = (
    ("<!-- harvest-tip:intake-in_ens_5afb3e19043c -->", "bob/tests/test_fr7147_tray_start_model.py"),
    (
        "<!-- harvest-tip:intake-in_ens_417429a5d2c1 -->",
        "DONE without merge gate",
    ),
    (
        "<!-- harvest-tip:intake-in_79bb7a9dbccf4e52 -->",
        "Never NAK !BORED",
    ),
    (
        "<!-- harvest-tip:intake-in_ens_db2d0400da4c -->",
        "refresh FR1993 pins that assumed inproc-only",
    ),
)


def test_mrb11608_harvest_lessons_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    for anchor, needle in TIPS:
        assert text.count(anchor) == 1
        start = text.index(anchor)
        assert start < eof
        window = text[start : start + 500]
        assert needle in window