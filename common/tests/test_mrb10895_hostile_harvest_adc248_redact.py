"""MRB #10895: format_bounded_priority_out redact lesson in harvest honesty box."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
ANCHOR = "harvest-tip:intake-in_adc2481672734826"
NEEDLE = (
    "format_bounded_priority_out must call redact_priority_payload so CLI/WCF "
    "console paths scrub before IRC framing when console skips pre-redact"
)


def test_mrb10895_adc248_redact_lesson_contiguous_before_eof():
    raw = HARVEST.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert ANCHOR in text
    assert NEEDLE in text
    assert text.index(ANCHOR) < text.index(NEEDLE) < eof
    assert text.count(ANCHOR) == 1