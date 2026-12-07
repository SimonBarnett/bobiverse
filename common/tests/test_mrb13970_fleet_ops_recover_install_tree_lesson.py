"""MRB #13970: FR #13967 install-tree recover lesson lives in fleet-ops, not harvest."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FLEET = ROOT / "common" / ".grok" / "skills" / "bobiverse-fleet-ops" / "SKILL.md"
HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"

ANCHOR = "<!-- harvest-tip:intake-in_ens_fa2ea47cd97f -->"
NEEDLE = "pass StateDir into Restore-BobiverseServiceAfterFailedInstall"


def test_mrb13970_lesson_in_fleet_ops_before_eof():
    text = FLEET.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(ANCHOR) == 1
    start = text.index(ANCHOR)
    assert start < eof
    assert NEEDLE in text[start : start + 500]


def test_mrb13970_lesson_not_in_harvest_skill():
    text = HARVEST.read_text(encoding="utf-8")
    assert ANCHOR not in text
    assert NEEDLE not in text