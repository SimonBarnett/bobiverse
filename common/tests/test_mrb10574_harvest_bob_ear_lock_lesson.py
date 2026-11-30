"""MRB #10574 pin: terminate leftover bob-ear.exe before exe copy (harvest lesson)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
NEEDLE = (
    "After sc stop ircBob, terminate leftover bob-ear.exe before copying the new exe. "
    "A stopped service can leave the process holding the file."
)


def test_mrb10574_bob_ear_lock_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert NEEDLE in text
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.index(NEEDLE) < eof
