"""MRB #11665: pin Set-StrictMode Get-Variable harvest lesson (intake in_ens_d058711ecff6)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

TIP = "<!-- harvest-tip:intake-in_ens_d058711ecff6 -->"
NEEDLE = (
    "Under Set-StrictMode read optional globals with Get-Variable"
)


def test_mrb11665_strictmode_getvariable_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(TIP) == 1
    start = text.index(TIP)
    assert start < eof
    window = text[start : start + max(320, len(NEEDLE) + 120)]
    assert NEEDLE in window
    assert "Get-BobiverseServiceAiDirs" in window
