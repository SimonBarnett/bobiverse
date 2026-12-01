"""Pin MRB #11137 lesson: diff-vs-main shrink + LOCKED bullet pins (MOVED from harvest tip)."""
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
MRB_SKILL = REPO_ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"


def test_mrb11137_diff_vs_main_lesson_contiguous_in_job_mrb_skill():
    text = MRB_SKILL.read_text(encoding="utf-8")
    assert "MRB diff shrinks after vision on main" in text
    assert "still hostile-read net-new skill/docs lines" in text
    assert "pin any new LOCKED acceptance bullets" in text
