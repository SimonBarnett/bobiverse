"""FR #11463: intake in_1048 gitjobs harvest tip matches POST /bob/v1/git writer (MRB #11443)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

ANCHOR = "<!-- harvest-tip:intake-in_1048e656c1d74bf2 -->"
STALE_GITHUB_ONLY = "must POST /bob/v1/github"


def test_fr11463_gitjobs_git_path_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(ANCHOR) == 1
    start = text.index(ANCHOR)
    assert start < eof
    window = text[start : start + 560]
    assert STALE_GITHUB_ONLY not in window
    assert "POST /bob/v1/git" in window
    assert "apply_github_event" in window
    assert "_write_git_db" in window
    assert "repository" in window.lower()
    assert 'POST /bob/v1/github (github_db_webhook' not in window