"""MRB #11241: pin SEAT-02 stack harvest lesson (intake in_ens_a999ad488665)."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"

NEEDLE = (
    "Stack SEAT-02 on fr-11068 branch: bob_seats fill + startworker stored cap; "
    "batch queue skips cooldown."
)
ANCHOR = "<!-- harvest-tip:intake-in_ens_a999ad488665 -->"


def test_mrb11241_seat02_stack_lesson_in_harvested_section():
    raw = SKILL.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8")
    assert "## Harvested lessons (intake)" in text
    idx = text.index("## Harvested lessons (intake)")
    chunk = text[idx:]
    assert ANCHOR in chunk
    anchor_pos = chunk.index(ANCHOR)
    assert NEEDLE in chunk[anchor_pos : anchor_pos + 400]
    assert "<<<<<<<" not in text
    assert ">>>>>>>" not in text
