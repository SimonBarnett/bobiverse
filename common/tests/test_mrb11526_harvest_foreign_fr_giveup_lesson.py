"""MRB #11526: pin foreign phantom-repo GIVEUP-after-ACK lesson (intake in_083b6b5151a84db3)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

TIP = "<!-- harvest-tip:intake-in_083b6b5151a84db3 -->"
NEEDLE = (
    "Foreign FR with no GitHub repo/issue: GIVEUP after ACK;"
    " never DONE with invented URL; chair fix is on main via #11514"
)


def test_mrb11526_foreign_fr_giveup_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(TIP) == 1
    assert text.count(NEEDLE) == 1
    start = text.index(TIP)
    assert start < eof
    window = text[start : start + max(400, len(NEEDLE) + 64)]
    assert NEEDLE in window