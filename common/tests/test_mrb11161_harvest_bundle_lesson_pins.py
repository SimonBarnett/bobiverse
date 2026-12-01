"""MRB #11161: bundled harvest lessons (net-new tips after #11157 fold)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

LESSONS = [
    (
        "<!-- harvest-tip:intake-in_58e522d518764c11 -->",
        "GrokMcpBootstrap dryRun must not call live grok mcp list",
    ),
    (
        "<!-- harvest-tip:intake-in_6eb7c9afcb9f4df5 -->",
        "bored-latency cloud nicks: honor digest seat_target=0 from ear suppress",
    ),
    (
        "<!-- harvest-tip:intake-in_9629d33d99cf4683 -->",
        "Wire new Jeeves monitor checks via tools/monitor/*.py",
    ),
]


def test_mrb11161_harvest_bundle_lessons_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count("<!-- harvest-lessons-eof -->") == 1
    for tip, needle in LESSONS:
        assert tip in text
        assert text.count(tip) == 1
        assert needle in text
        start = text.index(tip)
        assert start < eof
        assert needle in text[start : start + max(280, len(needle) + 40)]