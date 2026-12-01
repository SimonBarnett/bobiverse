"""MRB #11045 pins: bundled harvest lessons stay before harvest-lessons-eof."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

LESSONS = [
    (
        "<!-- harvest-tip:intake-in_3ea6df962a1e4ece -->",
        "via-intake TipForm-restore titles are shop FR receipts: seat closes NOT_PLANNED with #9462 pointer, not a new implement PR from redqueen",
    ),
    (
        "<!-- harvest-tip:intake-in_4c97705a548646c6 -->",
        "gitjobs FR-1: ship SQL DDL + gitjobs_migrate.py --dry-run in CI; walrus apply stays ops sqlcmd not seat pin",
    ),
    (
        "<!-- harvest-tip:intake-in_8247a8eea2f14952 -->",
        "After label webhooks, call offer_preplan.ingest_json_queue so !bored order tracks JSON before hourly resync.",
    ),
]


def test_mrb11045_harvest_bundle_lessons_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count("<!-- harvest-lessons-eof -->") == 1
    for tip, needle in LESSONS:
        assert tip in text
        assert needle in text
        assert text.count(needle) == 1
        assert text.index(tip) < eof
        assert text.index(needle) < eof
        assert needle in text[text.index(tip) : text.index(tip) + max(320, len(needle) + 40)]