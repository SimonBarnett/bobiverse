"""MRB #10740: tail-module hostile slice lesson belongs in bobiverse-bob-job-mrb."""
from __future__ import annotations

from repo_layout import ROOT

MRB = ROOT / "bob/.grok/skills/bobiverse-bob-job-mrb/SKILL.md"
HARVEST = ROOT / "common/.grok/skills/harvest/SKILL.md"


def test_mrb10740_job_mrb_skill_covers_tail_def_slice():
    text = MRB.read_text(encoding="utf-8")
    assert "Tail module def past a fixed byte slice" in text
    assert "module-level `def` or EOF" in text
    assert "harvest tip #10740 MOVED" in text


def test_mrb10740_harvest_skill_no_park_whole_def_bullet():
    harvest = HARVEST.read_text(encoding="utf-8")
    assert "pin the whole def (next module-level def or EOF)" not in harvest