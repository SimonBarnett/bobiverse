"""Hostile MRB #14529: docs/mrb/mrb-13377 merge chronology must not regress to 2025."""
from __future__ import annotations

from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
MRB_RECORD = REPO / "docs" / "mrb" / "mrb-13377.md"


def test_mrb14529_mrb13377_record_merge_year_2026():
    text = MRB_RECORD.read_text(encoding="utf-8")
    assert "merged 2026-12-05" in text
    assert "merged 2025-12-05" not in text
    assert text.endswith("\n")
