"""MRB #11009 pin: deduped harvest bundle keeps only novel lessons."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"
OVERLAY_UNIQUE = (
    "Walrus overlay: ircbob_ear uses _common.non_chair_overlay(require_missing_queue=False) "
    "and _missing_digest_overlay_blocked so unknown child probe does not fake ear-down"
)
OVERLAY_DUP = (
    "non_chair_overlay require_missing_queue=False plus "
    "_missing_digest_overlay_blocked narrows false digest EXIT1 on overlay hosts"
)
TIP_STALL = "<!-- harvest-tip:intake-in_ens_918f8c32f4c2 -->"
NEEDLE_STALL = (
    "When detect_self_review_deadlock fires false stalls on stale author_seats, "
    "enrich MRB rows and use _mrb_idle_block_reason like offer before idle-block checks."
)
TIP_OUTSTR = "<!-- harvest-tip:intake-in_0b79506d920a4733 -->"
NEEDLE_OUTSTR = (
    "In embedded WinPS launchers, reuse coerced capture blobs (outStr) for -match "
    "gates instead of raw stderr+stdout + joins"
)


def test_mrb11009_no_overlay_duplicate_and_novel_lessons():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(OVERLAY_UNIQUE) == 1
    assert OVERLAY_DUP not in text
    assert text.count(NEEDLE_STALL) == 1
    assert text.count(NEEDLE_OUTSTR) == 1
    assert text.index(TIP_STALL) < eof
    assert text.index(TIP_OUTSTR) < eof
    assert text.index(NEEDLE_STALL) < eof
    assert text.index(NEEDLE_OUTSTR) < eof