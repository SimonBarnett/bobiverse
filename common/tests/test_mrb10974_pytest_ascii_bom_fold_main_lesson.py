"""MRB #10974 MOVED: fold-main pytest-ascii-bom lesson lives in bobiverse-bob-job-mrb."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"
HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"


def test_job_mrb_fold_main_when_ps1_fix_on_main_contiguous():
    text = SKILL.read_text(encoding="utf-8")
    needle = (
        "pytest-ascii-bom fold when main has the ps1 fix "
        "(MRB #10974 / harvest tip in_056f254bc62e4a25 MOVED)"
    )
    assert needle in text
    idx = text.index(needle)
    window = text[idx : idx + 520]
    assert "fold `origin/main`" in window
    assert "keeping `_finalize` paths intact" in window
    assert "Do not park under `harvest/SKILL.md`" in window


def test_harvest_skill_must_not_carry_mrb10974_fold_lesson():
    """Wrong-book intake bullet must not land on main (MRB #10974)."""
    harvest = HARVEST.read_text(encoding="utf-8")
    assert "in_056f254bc62e4a25" not in harvest
    assert "resolve intake merge keeping _finalize path" not in harvest