"""MRB #11162: bundled harvest lessons contiguous before harvest-lessons-eof."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

LESSONS = [
    (
        "<!-- harvest-tip:intake-in_56e64143c0bc456f -->",
        "Start-BobFleetTray -ForceNew: Get-BobTrayPriorProcessHits excludes caller",
    ),
    (
        "<!-- harvest-tip:intake-in_58e522d518764c11 -->",
        "JeevesAgent LauncherFrCTests: dispose AgentLog before File.ReadAllText",
    ),
    (
        "<!-- harvest-tip:intake-in_6eb7c9afcb9f4df5 -->",
        "bored-latency cloud nicks: honor digest seat_target=0 from ear suppress",
    ),
    (
        "<!-- harvest-tip:intake-in_9629d33d99cf4683 -->",
        "Wire new Jeeves monitor checks via tools/monitor/*.py",
    ),
    (
        "<!-- harvest-tip:intake-in_b8122f6ec8984db2 -->",
        "Static pins for PowerShell -in tuples must use regex, not text.replace(space)",
    ),
]


def test_mrb11162_harvest_bundle_lessons_before_eof():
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
        assert needle in text[start : start + max(320, len(needle) + 40)]
        positions.append(start)
    assert positions == sorted(positions)
    for i in range(len(positions) - 1):
        gap = text[positions[i] : positions[i + 1]]
        assert "<!-- harvest-tip:" in gap