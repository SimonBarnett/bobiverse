"""MRB #11794: pin FR #11786 stale digest title-only gate lesson (intake in_7ffe921c7d184662)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

TIP = "<!-- harvest-tip:intake-in_7ffe921c7d184662 -->"
NEEDLE = (
    "Title-only Digest rows with empty labels/body are offer/assign gates "
    "until ensure_fr_queue_body repairs labels"
)


def test_mrb11794_stale_digest_title_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(TIP) == 1
    start = text.index(TIP)
    assert start < eof
    window = text[start : start + max(280, len(NEEDLE) + 80)]
    assert NEEDLE in window
    assert "BOB-G3 Depends-on fetch stays title-agnostic" in window