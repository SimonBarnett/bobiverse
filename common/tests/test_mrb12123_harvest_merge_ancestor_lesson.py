"""MRB #12123: re-verify acceptance on live main when MERGED != ancestor."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

ANCHOR = "<!-- harvest-tip:intake-in_b9e7602e9eb941ae -->"
NEEDLE = (
    "When PR MERGED but merge commit is not ancestor of main, "
    "re-verify acceptance on live main tip before DONE PASS."
)


def test_mrb12123_merge_ancestor_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(ANCHOR) == 1
    start = text.index(ANCHOR)
    assert start < eof
    assert NEEDLE in text[start : start + 280]