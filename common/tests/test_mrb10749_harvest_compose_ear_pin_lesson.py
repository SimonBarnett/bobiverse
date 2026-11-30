"""MRB #10749 pin: compose robocopy /XF bob-ear under no-update guards (FR #10671)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
NEEDLE = (
    "autoupdate.disabled and ear-pin.marker must exclude bob-ear.exe from compose robocopy, "
    "not only full sync skip (FR #10671)."
)


def test_mrb10749_compose_ear_pin_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert NEEDLE in text
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.index(NEEDLE) < eof
    assert "harvest-tip:intake-in_3a3b4cd6371c4930" in text