"""MRB #11523: gitjobs_ci workflow/check_run upsert harvest lesson pin."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

TIP = "<!-- harvest-tip:intake-in_ens_8c4d642defeb -->"
NEEDLE = (
    "gitjobs_ci: workflow_run/check_run upsert keyed by RepoId+Source+ExternalId;"
    " migrate dry-run must list 014_ci.sql at schema 14"
)


def test_mrb11523_gitjobs_ci_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(TIP) == 1
    assert text.count(NEEDLE) == 1
    start = text.index(TIP)
    assert start < eof
    window = text[start : start + max(400, len(NEEDLE) + 64)]
    assert NEEDLE in window