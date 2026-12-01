"""MRB #11269: gitjobs HTTP identity + airc-service-net ImagePath harvest tips."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

LESSONS = [
    (
        "<!-- harvest-tip:intake-in_ens_a92c9df8cb5f -->",
        "pin HTTP _identity and DELETE bare ids",
    ),
    (
        "<!-- harvest-tip:intake-in_1695954f21eb41ac -->",
        "coordinator reads Environment.GetCommandLineArgs() not OnStart args",
    ),
]


def test_mrb11269_harvest_bundle_lessons_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count("<!-- harvest-lessons-eof -->") == 1
    positions = []
    for tip, needle in LESSONS:
        assert text.count(tip) == 1, tip
        assert text.count(needle) == 1
        start = text.index(tip)
        assert start < eof
        window = text[start : start + max(320, len(needle) + 48)]
        assert needle in window
        positions.append(start)
    assert positions == sorted(positions)