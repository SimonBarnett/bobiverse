"""MRB #11361: gitjobs cutover harvest lesson pin (executable on current main)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"
ANCHOR = "<!-- harvest-tip:intake-in_02e5bd0e38e842f8 -->"
NEEDLE = "gitjobs_migrate.py --dry-run"


def test_mrb11361_gitjobs_cutover_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(ANCHOR) == 1
    start = text.index(ANCHOR)
    assert start < eof
    window = text[start : start + 400]
    assert NEEDLE in window
    assert "GITJOBS_SCHEMA_VERSION" in window
    assert "schema 13" not in window
    assert "/gitlocal allowlist" not in window