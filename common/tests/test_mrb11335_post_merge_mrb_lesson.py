"""MRB #11335: post-merge MRB harvest tip (intake in_ens_4f76ff298508)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

ANCHOR = "<!-- harvest-tip:intake-in_ens_4f76ff298508 -->"
NEEDLE = (
    "Post-merge MRB: checkout headRefOid worktree, re-run hostile pins, "
    "board PASS @ sha, DONE without merge gate"
)


def test_mrb11335_post_merge_mrb_lesson_single_anchor_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(ANCHOR) == 1
    start = text.index(ANCHOR)
    assert start < eof
    assert NEEDLE in text[start : start + 420]