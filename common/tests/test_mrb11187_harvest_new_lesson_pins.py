"""MRB #11187: net-new harvest tips (post-fold) contiguous before harvest-lessons-eof."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

# CS-07 + shell verb tips landed on main via sibling intake merges (#11185 / #11186).
LESSONS = [
    (
        "<!-- harvest-tip:intake-in_4c7053876c284ccc -->",
        "separate decimal elseif in Get-ProvHashMap",
    ),
    (
        "<!-- harvest-tip:intake-in_a464a6dc7af44ba4 -->",
        "wire GIVEUP mrb-head-closed",
    ),
]


def test_mrb11187_harvest_bundle_lessons_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count("<!-- harvest-lessons-eof -->") == 1
    positions = []
    for tip, needle in LESSONS:
        assert tip in text
        assert text.count(tip) == 1
        assert needle in text
        assert text.count(needle) == 1
        start = text.index(tip)
        assert start < eof
        assert needle in text[start : start + max(360, len(needle) + 40)]
        positions.append(start)
    assert positions == sorted(positions)
    for i in range(len(positions) - 1):
        gap = text[positions[i] : positions[i + 1]]
        assert "<!-- harvest-tip:" in gap