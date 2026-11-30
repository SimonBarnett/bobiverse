"""MRB #10834 hostile: harvest lesson pins exact-title skip_fr vs worker_start_model intake."""
from __future__ import annotations

from repo_layout import ROOT

HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
NEEDLE = (
    "Exact-title issue_skip_fr_reason rules must match"
    " worker_start_model intake title byte-for-byte"
)
ANCHOR = "harvest-tip:intake-in_dd874de2ae154cb1"


def test_mrb10834_hostile_exact_title_skip_fr_lesson_contiguous():
    text = HARVEST.read_text(encoding="utf-8")
    assert NEEDLE in text
    assert ANCHOR in text
    assert text.index(ANCHOR) < text.index(NEEDLE) < text.index("<!-- harvest-lessons-eof -->")
    assert not HARVEST.read_bytes().startswith(b"\xef\xbb\xbf")