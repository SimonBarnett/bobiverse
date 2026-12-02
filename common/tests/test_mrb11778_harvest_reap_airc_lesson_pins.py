"""MRB #11778: harvest tip bundle (reap silent receipts + FR #11771 ImagePath)."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"

LESSONS = (
    (
        "<!-- harvest-tip:intake-in_ens_d024910155fa -->",
        "silent intake rows are audit receipts",
        "never open an implement PR",
    ),
    (
        "<!-- harvest-tip:intake-in_19f4e0b76bd04421 -->",
        "read prior ImagePath for --transport/--ws-url",
        "classify connect-selftest with probe text before throw",
    ),
)


def test_mrb11778_harvest_lessons_before_eof_contiguous():
    text = HARVEST.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    for tip, *needles in LESSONS:
        assert tip in text
        pos = text.index(tip)
        assert pos < eof
        window = text[pos : pos + 420]
        for needle in needles:
            assert needle in window