"""MRB #10675 pin: intake dupes on gh 401 -> canonical FR #10592 harvest tip."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"
NEEDLE = (
    "Intake dupes on gh 401: implement on canonical FR #10592; "
    "close dupes with Duplicate of #N / fixed by PR #M"
)
TIP = "<!-- harvest-tip:intake-in_409ede8999634ca8 -->"


def test_mrb10675_intake_gh401_dupe_canonical_tip_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert NEEDLE in text
    assert TIP in text
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.index(NEEDLE) < eof
    assert text.index(TIP) < text.index(NEEDLE)