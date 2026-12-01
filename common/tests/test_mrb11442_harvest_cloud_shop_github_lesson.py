"""MRB #11442: pin cloud shop github.token / bob-ear H2 hostile-test lesson (intake in_06dd85d4c4e441fd)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

ANCHOR = "<!-- harvest-tip:intake-in_06dd85d4c4e441fd -->"
NEEDLE = (
    "Cloud shop seats share worker github.token; omit .github/workflows on FR tips; "
    "pin exact bob-ear H2 in hostile tests not loose FR number grep."
)


def test_mrb11442_cloud_shop_github_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(ANCHOR) == 1
    start = text.index(ANCHOR)
    assert start < eof
    assert NEEDLE in text[start : start + 400]