"""MRB #11929: MOVED cloud skill-dag lesson lives in bobiverse-bob-job-mrb (not harvest)."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
JOB_MRB = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"
HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"

NEEDLE = (
    "When the catalog still lists only the `cursor` namespace (no `skill-dag`), "
    "continue this MRB from `bob/.grok/skills/bobiverse-bob-job-mrb/SKILL.md`"
)


def test_mrb11929_cloud_cursor_namespace_lesson_in_job_mrb():
    text = JOB_MRB.read_text(encoding="utf-8")
    assert NEEDLE in text


def test_mrb11929_cloud_cursor_namespace_not_in_harvest_skill():
    text = HARVEST.read_text(encoding="utf-8")
    assert "only the `cursor` namespace" not in text