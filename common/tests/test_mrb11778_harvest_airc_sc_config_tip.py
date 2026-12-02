"""MRB #11778: Airc native IRC tail + connect-selftest harvest tip only."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

ANCHOR = "<!-- harvest-tip:intake-in_19f4e0b76bd04421 -->"
NEEDLE = (
    "When sc config rebuilds native IRC tail, read prior ImagePath for "
    "--transport/--ws-url; classify connect-selftest with probe text before throw."
)


def test_mrb11778_sc_config_selftest_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(ANCHOR) == 1
    start = text.index(ANCHOR)
    assert start < eof
    assert NEEDLE in text[start : start + 420]


def test_mrb11778_reap_tip_not_duplicated_in_harvest():
    text = SKILL.read_text(encoding="utf-8")
    needle = (
        "reap: silent intake rows are audit receipts after the live watchdog acts"
    )
    assert text.count(needle) == 1