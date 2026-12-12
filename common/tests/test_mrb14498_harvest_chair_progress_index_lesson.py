"""MRB #14498: pin chair_progress IndexError harvest lesson (intake in_ens_dadac3a2ed34)."""
from pathlib import Path

HARVEST = (
    Path(__file__).resolve().parents[2]
    / "common"
    / ".grok"
    / "skills"
    / "harvest"
    / "SKILL.md"
)

TIP = "<!-- harvest-tip:intake-in_ens_dadac3a2ed34 -->"
NEEDLE = (
    "When chair_progress IndexError escapes progress_snapshot on shallow paths, "
    "wrap check() and retry non_chair_overlay with cached live report like health.py "
    "before EXIT 2."
)


def test_mrb14498_harvest_chair_progress_index_lesson():
    text = HARVEST.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert text.count(TIP) == 1
    eof = text.index("<!-- harvest-lessons-eof -->")
    idx = text.index(TIP)
    assert idx < eof
    window = text[idx : idx + max(400, len(NEEDLE) + 80)]
    assert NEEDLE in window