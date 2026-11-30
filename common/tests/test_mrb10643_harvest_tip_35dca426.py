"""MRB #10643 pin: comment-only duplicate-close receipt FR harvest tip."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"
NEEDLE = (
    "Comment-only duplicate-close FRs: close the receipt issue and DONE with merged PR "
    "covering canonical issue (#10613 for #10573)."
)
TIP = "<!-- harvest-tip:intake-in_35dca426746840ef -->"


def test_mrb10643_comment_only_duplicate_close_tip_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert NEEDLE in text
    assert TIP in text
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.index(NEEDLE) < eof