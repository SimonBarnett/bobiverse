"""MRB #11118: three net-new harvest lessons after folding main (no duplicate bundle)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

LESSONS = [
    (
        "<!-- harvest-tip:intake-in_5488c11a47f34f07 -->",
        "default database git not gitjobs",
    ),
    (
        "<!-- harvest-tip:intake-in_875efb2a78374927 -->",
        "runtime_bobreport_py_sha256 to the installed bobreport.py hash",
    ),
    (
        "<!-- harvest-tip:intake-in_9e7b1e7b0543428a -->",
        "never throw from Get-AircServiceState",
    ),
]


def test_mrb11118_net_new_harvest_lessons_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    for tip, needle in LESSONS:
        assert tip in text
        assert needle in text
        assert text.index(tip) < eof
        assert needle in text[text.index(tip) : text.index(tip) + max(360, len(needle) + 40)]