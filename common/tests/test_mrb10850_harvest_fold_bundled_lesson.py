"""MRB #10850 hostile: harvest fold-main when intake bundles an already-merged bullet."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
NEEDLE = (
    "exception_log_fields(exc) lesson belongs in harvest; "
    "fold main when intake bundles a bullet already merged"
)
ANCHOR = "harvest-tip:intake-in_0cb058627a80442f"
A3526 = "harvest-tip:intake-in_a3526afb7f984bc3"


def test_mrb10850_hostile_fold_bundled_harvest_lesson_contiguous():
    text = HARVEST.read_text(encoding="utf-8")
    assert NEEDLE in text
    assert ANCHOR in text
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.index(ANCHOR) < text.index(NEEDLE) < eof
    assert text.count(A3526) == 1
    assert not HARVEST.read_bytes().startswith(b"\xef\xbb\xbf")