"""MRB #10887: pin FR #10027 default-prepare harvest lesson (distinct from #10026 sdk_exec tip)."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
INTAKE = "harvest-tip:intake-in_e09830138adb49a0"
PRIOR = "harvest-tip:intake-in_ceca926c233441d1"
NEEDLE = (
    "Default PRIORITY prepare wires airc_priority_cli; legacy WINRUN and WCF prepare "
    "stay behind AIRC_PRIORITY_PREPARE_LEGACY and AIRC_PRIORITY_WCF_PREPARE."
)


def test_mrb10887_hostile_priority_cli_default_prepare_lesson():
    raw = HARVEST.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8")
    assert text.count(INTAKE) == 1
    assert NEEDLE in text
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.index(PRIOR) < text.index(INTAKE) < text.index(NEEDLE) < eof