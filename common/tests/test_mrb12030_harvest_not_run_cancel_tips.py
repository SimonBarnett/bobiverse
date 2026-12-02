"""MRB #12030: harvest tips for not-run (FR65), reap silent receipt, closed-cancel ACC."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

TIPS = (
    (
        "<!-- harvest-tip:intake-in_743cc1210c6b4968 -->",
        "not-run is not FR8017 deterministic cooldown",
        "giveup_seats on unaccepted",
    ),
    (
        "<!-- harvest-tip:intake-in_2d152042afeb4e3b -->",
        "reap: silent Start-Bob receipts",
        "reap_silent_receipt",
    ),
    (
        "<!-- harvest-tip:intake-in_241cfbe09aba4ea6 -->",
        "drop_closed_cancel_notified_accepted",
        "cancel_notified",
    ),
)


def _eof_index(text: str) -> int:
    return text.index("<!-- harvest-lessons-eof -->")


def test_mrb12030_harvest_tips_before_eof_unique():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = _eof_index(text)
    for anchor, needle_a, needle_b in TIPS:
        assert text.count(anchor) == 1, anchor
        start = text.index(anchor)
        assert start < eof, anchor
        window = text[start : start + 360]
        assert needle_a in window, anchor
        assert needle_b in window, anchor