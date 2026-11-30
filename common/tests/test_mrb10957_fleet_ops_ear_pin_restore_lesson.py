"""MRB #10957 pin: fleet-ops harvest lesson on ear-pin restore_source (FR #10663)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "bobiverse-fleet-ops" / "SKILL.md"
NEEDLE = (
    "ear-pin.marker restore_source uses bob-ear.exe.bak or scripts\\bob-ear.exe.bak "
    "--- doubled scripts\\ prefix creates wrong restore target if a stray "
    "scripts\\scripts\\ tree exists."
)
TIP = "<!-- harvest-tip:intake-in_547b6bb7e80c42d4 -->"


def test_mrb10957_ear_pin_restore_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert NEEDLE in text
    assert TIP in text
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.index(NEEDLE) < eof
    assert text.index(TIP) < text.index(NEEDLE)