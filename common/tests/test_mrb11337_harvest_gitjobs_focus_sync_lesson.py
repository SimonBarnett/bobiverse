"""MRB #11337: empty-chair gitjobs focus sync harvest tip before eof."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

ANCHOR = "<!-- harvest-tip:intake-in_c43e27928f064b57 -->"
NEEDLE = (
    "Empty chair focus.json must hit _sync_focus_repos_mssql global InFocus clear without NOT IN"
)


def test_mrb11337_gitjobs_focus_lesson_single_anchor_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(ANCHOR) == 1
    start = text.index(ANCHOR)
    assert start < eof
    assert NEEDLE in text[start : start + 320]