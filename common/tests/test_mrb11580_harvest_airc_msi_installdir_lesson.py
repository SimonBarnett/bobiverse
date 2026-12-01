"""MRB #11580: pin airc MSI INSTALLDIR + dot-source service-control harvest tip (FR #10030 class)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

ANCHOR = "<!-- harvest-tip:intake-in_701134c9eb7e4fae -->"
NEEDLE = (
    "airc MSI INSTALLDIR follows the folder that contains the MSI (FR #10030). "
    "airc 3.0.0 install fails until service-control helpers are loaded in script scope"
)


def test_mrb11580_airc_msi_installdir_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(ANCHOR) == 1
    start = text.index(ANCHOR)
    assert start < eof
    assert NEEDLE in text[start : start + 400]