"""FR #10813: harvest tip in_e749f009 lesson homes in bobiverse-bob-job-mrb."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent
SKILL = ROOT / ".grok/skills/bobiverse-bob-job-mrb/SKILL.md"
HARVEST = REPO / "common/.grok/skills/harvest/SKILL.md"
FR10601 = REPO / "common/tests/test_fr10601_second_writer_bob_ear.py"

NEEDLE = (
    "When mergeStateStatus is DIRTY, fold main before PASS; "
    "reconcile Bobiverse-Common function inserts keep-both; "
    "hostile string windows must span full def not fixed char count"
)


def test_fr10813_lesson_in_mrb_harvested_section_full_tail():
    raw = SKILL.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8")
    assert NEEDLE in text
    section_start = text.index("## Harvested lessons")
    # MRB #10712: pin the whole harvested-lessons tail, not a fixed char window.
    section = text[section_start:]
    assert NEEDLE in section
    assert "10712" in section or "test_fr10601" in section
    assert "DIRTY/CONFLICTING with auto-merge armed" in section


def test_fr10813_intake_anchor_stays_harvest_only():
    harvest = HARVEST.read_text(encoding="utf-8")
    mrb = SKILL.read_text(encoding="utf-8")
    assert "in_e749f009" in harvest
    assert NEEDLE in harvest
    assert "in_e749f009" not in mrb
    assert NEEDLE in mrb


def test_fr10601_reference_uses_full_def_not_fixed_slice():
    text = FR10601.read_text(encoding="utf-8")
    assert "def start_from_ear" in text
    idx = text.index("def start_from_ear")
    assert "1200" in text[idx : idx + 800] or "whole def" in text