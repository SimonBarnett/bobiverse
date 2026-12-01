"""MRB #11513: pin cloud foreign-repo workspace lesson (intake in_01cc07c997574e62)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

TIP = "<!-- harvest-tip:intake-in_01cc07c997574e62 -->"
NEEDLE = (
    "Never use bob install_root as workspace for foreign FR repos;"
    " NACK product_repo_missing on GitHub 404/410 before ACK."
)


def test_mrb11513_foreign_repo_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(TIP) == 1
    assert text.count(NEEDLE) == 1
    start = text.index(TIP)
    assert start < eof
    window = text[start : start + max(400, len(NEEDLE) + 64)]
    assert NEEDLE in window