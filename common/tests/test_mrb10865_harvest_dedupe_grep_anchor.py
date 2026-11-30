"""MRB #10865: grep-main before dropping bundled harvest tip; anchor count==1."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
INTAKE = "harvest-tip:intake-in_ddc01c33a92f4775"
PRIOR = "harvest-tip:intake-in_ens_80e697314b3e"
NEEDLE = (
    "Before dropping a bundled harvest tip, grep main for the intake anchor; "
    "dedupe FAIL needs restore PR + count==1 hostile test"
)


def test_mrb10865_hostile_dedupe_grep_anchor_lesson():
    raw = HARVEST.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8")
    assert text.count(INTAKE) == 1
    assert NEEDLE in text
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.index(PRIOR) < text.index(INTAKE) < text.index(NEEDLE) < eof