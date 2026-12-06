"""MRB #13746: pin MOVED pack-script MSI glob lesson (intake in_ens_bf4aeb601c37)."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"
HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
TIP = "<!-- harvest-tip:intake-in_ens_bf4aeb601c37"
NEEDLE = "forbid MSI/chair globs (`jeeves-*.msi`), not bare `jeeves-*`"


def test_mrb13746_lesson_contiguous_in_job_mrb():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert text.count("intake-in_ens_bf4aeb601c37") == 1
    start = text.index(TIP)
    window = text[start : start + max(500, len(NEEDLE) + 80)]
    assert NEEDLE in window
    assert "Pack-JeevesAgentRelease" in window
    assert "harvest-lessons-eof" in text[text.index(NEEDLE) :]


def test_mrb13746_wrong_book_harvest_absent():
    h = HARVEST.read_text(encoding="utf-8")
    assert "intake-in_ens_bf4aeb601c37" not in h
    assert NEEDLE not in h
