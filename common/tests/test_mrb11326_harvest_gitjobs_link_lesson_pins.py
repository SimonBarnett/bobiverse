"""MRB #11326: pin harvest gitjobs _link_job_repos_mssql lesson (intake in_290f831117764498)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

TIP = "<!-- harvest-tip:intake-in_290f831117764498 -->"
NEEDLE = (
    "gitjobs MSSQL sync must call _link_job_repos_mssql after job upserts"
)


def test_mrb11326_gitjobs_link_repo_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(TIP) == 1
    start = text.index(TIP)
    assert start < eof
    window = text[start : start + max(240, len(NEEDLE) + 48)]
    assert NEEDLE in window