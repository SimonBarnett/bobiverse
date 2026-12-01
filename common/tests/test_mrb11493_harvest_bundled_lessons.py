"""MRB #11493: pin bundled harvest lessons before harvest-lessons-eof."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"

LESSONS = (
    (
        "<!-- harvest-tip:intake-in_2611a5de78f84c7f -->",
        "Pack-BobiverseRelease must stage it",
        "pyodbc embed assert",
    ),
    (
        "<!-- harvest-tip:intake-in_a95570474d474043 -->",
        "follow-up fix(mrb-N) fold PR",
        "pr==push path sets",
    ),
    (
        "<!-- harvest-tip:intake-in_c09dddf8cf354abd -->",
        "skip label Agents like CS MenuItems path",
        "stub+live pytest",
    ),
)


def test_mrb11493_harvest_lessons_before_eof_contiguous():
    text = HARVEST.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    for tip, *needles in LESSONS:
        assert tip in text
        assert text.count(tip) == 1
        pos = text.index(tip)
        assert pos < eof
        window = text[pos : pos + 420]
        for needle in needles:
            assert needle in window