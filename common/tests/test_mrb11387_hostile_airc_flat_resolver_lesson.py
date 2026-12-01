"""MRB #11387: t773u flat scripts — Resolve-BobiverseAircServiceControlScript PSScriptRoot lesson."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

ANCHOR = "<!-- harvest-tip:intake-in_a2291c9767504a97 -->"
NEEDLE = (
    "t773u flat scripts: Resolve-BobiverseAircServiceControlScript must probe "
    "Join-Path PSScriptRoot Invoke-AircServiceControl.ps1 like intake report resolver"
)


def test_mrb11387_intake_lesson_single_anchor_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(ANCHOR) == 1
    start = text.index(ANCHOR)
    assert start < eof
    assert NEEDLE in text[start : start + 500]