"""MRB #11236: pin FR #11070 seat-drain harvest lesson; forbid fake !seats shrink verb."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"

NEEDLE = (
    "!seats ON|OFF|<n> (FR #11070): when live seats exceed new max, drain highest -cloudXX "
    "via run/seats-drain; max 0 sets run/startworker/startworker.disabled"
)
FORBIDDEN = "!seats shrink:"


def test_mrb11236_seats_drain_lesson_in_harvested_section():
    raw = SKILL.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8")
    assert "## Harvested lessons (intake)" in text
    idx = text.index("## Harvested lessons (intake)")
    chunk = text[idx:]
    assert NEEDLE in chunk
    assert FORBIDDEN not in text
    assert "<<<<<<<" not in text
    assert ">>>>>>>" not in text
    assert "<!-- harvest-tip:intake-in_3315510717dd429a -->" in text