"""MRB #10962: pin dynamic-import build-bob-ear path filter harvest lesson."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HARVEST = ROOT / "common" / ".grok/skills/harvest" / "SKILL.md"
TIP = "<!-- harvest-tip:intake-in_bbfdf61e35254135 -->"
NEEDLE = (
    "Dynamic-import ear modules still need explicit build-bob-ear path pins "
    "when absent from frozen-graph CI sync"
)


def test_mrb10962_harvest_dynamic_import_build_bob_ear_before_eof():
    text = HARVEST.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert TIP in text
    assert NEEDLE in text
    assert text.index(TIP) < eof
    tip_start = text.index(TIP)
    bullet = text[tip_start : tip_start + 280]
    assert NEEDLE in bullet