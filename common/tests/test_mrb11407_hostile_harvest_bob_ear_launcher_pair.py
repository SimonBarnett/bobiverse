"""MRB #11407: pin BobHome / Select-BobEarLaunch paired launcher lesson before harvest-lessons-eof."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

ANCHOR = "<!-- harvest-tip:intake-in_ens_22f6a932622b -->"
NEEDLE = "Select-BobEarLaunch.ps1 must ship as a pair"


def test_mrb11407_bob_ear_launcher_pair_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    eof = text.index("<!-- harvest-lessons-eof -->")
    start = text.index(ANCHOR)
    assert start < eof
    assert NEEDLE in text[start : start + 500]