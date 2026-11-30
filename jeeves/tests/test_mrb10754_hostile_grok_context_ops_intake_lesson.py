"""MRB #10754 hostile: harvest lesson grok-context gap must not use report_message."""
from __future__ import annotations

from pathlib import Path

from repo_layout import ROOT

HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
LESSONS = ROOT / "common" / ".grok" / "skills" / "harvest" / "lessons.md"


def _book_text() -> str:
    return (
        HARVEST.read_text(encoding="utf-8")
        + "\n"
        + LESSONS.read_text(encoding="utf-8")
    )


def test_mrb10754_hostile_grok_context_gap_ops_intake_not_report_message_contiguous():
    text = _book_text()
    needle = (
        "Expected FR #9258 grok-context gap must not use runtime_failure.report_message"
    )
    assert needle in text
    assert "titles look like crash FRs" in text
    assert "intake-in_cde9563fa4e24831" in text


def test_mrb10754_hostile_lesson_line_ascii():
    raw = HARVEST.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    line = next(
        ln
        for ln in _book_text().splitlines()
        if "grok-context gap must not use runtime_failure.report_message" in ln
    )
    assert all(ord(ch) < 128 for ch in line), repr(line)