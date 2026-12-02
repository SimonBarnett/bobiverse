"""MRB #11766: harvest fleet-helper assert placement + Airc sc-config digest (intake in_e80639112be34f26)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

FLEET_ANCHOR = "<!-- harvest-tip:intake-in_4acf5a2b1c5b409e -->"
FLEET_NEEDLE = (
    "When common.ps1 fleet helpers split, assert calls in the function block "
    "that actually contains them, not the dot-source Import slice"
)
AIR_ANCHOR = "<!-- harvest-tip:intake-in_e80639112be34f26 -->"
AIR_NEEDLE = (
    "Hidden Airc MSI sc config: direct sc then SYSTEM full config argv "
    "then registry when SCM key exists"
)


def test_mrb11766_fleet_helpers_harvest_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    start = text.index(FLEET_ANCHOR)
    assert start < eof
    assert text.count(FLEET_ANCHOR) == 1
    window = text[start : start + 420]
    assert FLEET_NEEDLE in window


def test_mrb11766_airc_sc_config_digest_harvest_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    eof = text.index("<!-- harvest-lessons-eof -->")
    start = text.index(AIR_ANCHOR)
    assert start < eof
    assert text.count(AIR_ANCHOR) == 1
    window = text[start : start + 380]
    assert AIR_NEEDLE in window