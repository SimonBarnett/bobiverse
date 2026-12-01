"""FR #11463: intake in_1048 gitjobs harvest tip names /github + apply_github_event."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

ANCHOR = "<!-- harvest-tip:intake-in_1048e656c1d74bf2 -->"
STALE = "When gitjobs lives on POST /bob/v1/git"


def test_fr11463_gitjobs_github_route_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(ANCHOR) == 1
    start = text.index(ANCHOR)
    assert start < eof
    window = text[start : start + 500]
    assert STALE not in window
    assert "POST /bob/v1/github" in window
    assert "github_db_webhook.apply_github_event" in window
    assert "GIT_EVENTS" in window
    assert "_write_git_db before the GIT_EVENTS" not in window