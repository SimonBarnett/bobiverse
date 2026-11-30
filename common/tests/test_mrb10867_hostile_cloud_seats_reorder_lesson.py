"""MRB #10867: pin cloud_seats_suppressed_detail reorder harvest lesson."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
INTAKE = "harvest-tip:intake-in_a7b66d04b8554f75"
PRIOR = "harvest-tip:intake-in_ddc01c33a92f4775"
NEEDLE = (
    "When reordering cloud_seats_suppressed_detail, run test_fr10547 and bored_due pins "
    "in the same pytest batch --- big single-file edits can delete unrelated helpers on the branch."
)


def test_mrb10867_hostile_cloud_seats_reorder_lesson():
    raw = HARVEST.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8")
    assert text.count(INTAKE) == 1
    assert NEEDLE in text
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.index(PRIOR) < text.index(INTAKE) < text.index(NEEDLE) < eof