"""MRB #11117: bob-ear FR #7548 hash mismatch PAUSED/NSSM harvest lesson."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

TIP = "<!-- harvest-tip:intake-in_875efb2a78374927 -->"
NEEDLE = (
    "When bob-ear.exe dies in the first two seconds with FR #7548 hash mismatch, "
    "set runtime_bobreport_py_sha256 to the installed bobreport.py hash and restart ircBob. "
    "sc continue does not clear that PAUSED state."
)


def test_mrb11117_harvest_bobreport_paused_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert TIP in text
    assert NEEDLE in text
    assert text.count(NEEDLE) == 1
    assert text.index(TIP) < eof
    window = text[text.index(TIP) : text.index(TIP) + len(NEEDLE) + 80]
    assert NEEDLE in window