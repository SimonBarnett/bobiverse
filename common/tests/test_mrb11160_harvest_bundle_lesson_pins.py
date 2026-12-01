"""MRB #11160 pins: overlay harvest tips stay before harvest-lessons-eof."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

LESSONS = [
    (
        "<!-- harvest-tip:intake-in_56e64143c0bc456f -->",
        "Get-BobTrayPriorProcessHits excludes caller PID+ancestors",
    ),
    (
        "<!-- harvest-tip:intake-in_58e522d518764c11 -->",
        "GrokMcpBootstrap dryRun must not call live grok mcp list",
    ),
    (
        "<!-- harvest-tip:intake-in_6eb7c9afcb9f4df5 -->",
        "bored-latency cloud nicks: honor digest seat_target=0 from ear suppress",
    ),
]


def test_mrb11160_harvest_bundle_lessons_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count("<!-- harvest-lessons-eof -->") == 1
    for tip, needle in LESSONS:
        assert tip in text
        assert needle in text
        assert text.index(tip) < eof
        assert text.index(needle) < eof
        window = text[text.index(tip) : text.index(tip) + max(320, len(needle) + 48)]
        assert needle in window