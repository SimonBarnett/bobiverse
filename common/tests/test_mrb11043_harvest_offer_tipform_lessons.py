"""MRB #11043: pin novel offer-stamp + TipForm-restore harvest lessons."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

TIP_OFFER = "<!-- harvest-tip:intake-in_1b6d327d31054e4b -->"
NEEDLE_OFFER = (
    "offer_focus_top default checkers are None; "
    "depends_issue_open_checker is heal/sweep only"
)
TIP_TIPFORM = "<!-- harvest-tip:intake-in_3ea6df962a1e4ece -->"
NEEDLE_TIPFORM = (
    "via-intake TipForm-restore titles are shop FR receipts: "
    "seat closes NOT_PLANNED with #9462 pointer, not a new implement PR from redqueen"
)


def test_mrb11043_novel_lessons_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(NEEDLE_OFFER) == 1
    assert text.count(NEEDLE_TIPFORM) == 1
    assert text.index(TIP_OFFER) < eof
    assert text.index(TIP_TIPFORM) < eof
    assert text.index(NEEDLE_OFFER) < eof
    assert text.index(NEEDLE_TIPFORM) < eof