"""MRB #10913: pin harvest lesson for SCM SERVICE_TABLE_ENTRY WINFUNCTYPE sentinel (FR #10902)."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"
ANCHOR = "harvest-tip:intake-in_3da791413a8f4ca7"
LESSON = (
    "SCM SERVICE_TABLE_ENTRY sentinel row: never assign None to WINFUNCTYPE fields "
    "--- leave calloc row 1 alone."
)


def test_mrb10913_harvest_scm_service_table_lesson_contiguous():
    text = SKILL.read_text(encoding="utf-8")
    assert ANCHOR in text
    anchor = text.index(ANCHOR)
    window = text[anchor : anchor + 400]
    assert LESSON in window