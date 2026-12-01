"""MRB #11281: pin harvest lesson for ear-supervisor !seats fill (intake in_a615c22af6774fdb)."""
from __future__ import annotations

import inspect
from pathlib import Path

import ear_cloud_workers as ecw

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"

NEEDLE = (
    "When !seats fill moves off startworker queue to ear supervisor, pin run_pair "
    "cloud-seat-max and should_restart in hostile tests"
)
ANCHOR = "<!-- harvest-tip:intake-in_a615c22af6774fdb -->"


def test_mrb11281_seats_ear_fill_lesson_in_harvested_section():
    raw = SKILL.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8")
    assert "## Harvested lessons (intake)" in text
    idx = text.index("## Harvested lessons (intake)")
    chunk = text[idx:]
    assert ANCHOR in chunk
    anchor_pos = chunk.index(ANCHOR)
    assert NEEDLE in chunk[anchor_pos : anchor_pos + 500]
    assert "<<<<<<<" not in text
    assert ">>>>>>>" not in text


def test_mrb11281_product_symbols_match_lesson():
    text = inspect.getsource(ecw.run_pair)
    assert "cloud-seat-max" in text
    assert "should_restart_cloud_seat" in text


def test_mrb11281_ear_supervisor_start_from_ear_calls_run_pair():
    """Lesson: fill/max wiring lives on the ear supervisor path, not the startworker queue."""
    text = inspect.getsource(ecw.start_from_ear)
    assert "run_pair(" in text
    assert "cloud_seats_suppressed" in text