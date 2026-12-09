"""MRB #14224 / FR #14222: pin dual-ETag lesson home after MOVED from harvest #14224."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MRB_SKILL = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"
HARVEST_SKILL = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"

TIP = "<!-- harvest-tip:intake-in_ens_80da1b54c257 MOVED from harvest PR #14224 -->"
NEEDLE = (
    "when dual ETag 304 strands CLOSED issues behind resync_open_issues for non-focus repos, "
    "force issue refresh for any repo with FR rows in unaccepted/accepted"
)


def test_mrb14224_dual_etag_lesson_contiguous_in_job_mrb():
    """Lesson lives in bobiverse-bob-job-mrb after MOVED from harvest #14224."""
    text = MRB_SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert text.count(TIP) == 1
    assert text.count(NEEDLE) == 1
    start = text.index(TIP)
    window = text[start : start + max(450, len(NEEDLE) + 80)]
    assert NEEDLE in window
    assert "common/.grok/skills/harvest" in window


def test_mrb14224_harvest_skill_lacks_dual_etag_fr14222_tip():
    """Harvest SKILL must not carry this MRB playbook (CAST IRON / FR #14222 intake)."""
    text = HARVEST_SKILL.read_text(encoding="utf-8")
    assert NEEDLE not in text
    assert "<!-- harvest-tip:intake-in_ens_80da1b54c257 -->" not in text