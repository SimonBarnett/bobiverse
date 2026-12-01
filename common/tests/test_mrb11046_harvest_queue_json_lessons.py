"""MRB #11046 pin: queue SoT + label webhook preplan lessons in harvest SKILL."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

QUEUE_TIP = "<!-- harvest-tip:intake-in_cec33a9adf3447f4 -->"
QUEUE_NEEDLE = (
    "When cutting queue.json SoT, test _load_queue_unlocked_for_offer in isolation "
    "--- full offer_focus_top still touches queue.json for legacy heals"
)

PREPLAN_TIP = "<!-- harvest-tip:intake-in_8247a8eea2f14952 -->"
PREPLAN_NEEDLE = (
    "After label webhooks, call offer_preplan.ingest_json_queue so !bored order "
    "tracks JSON before hourly resync."
)

OVERLAY_DUP = (
    "non_chair_overlay require_missing_queue=False plus "
    "_missing_digest_overlay_blocked narrows false digest EXIT1 on overlay hosts"
)


def test_mrb11046_queue_and_preplan_lessons_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert OVERLAY_DUP not in text
    assert text.count(QUEUE_NEEDLE) == 1
    assert text.count(PREPLAN_NEEDLE) == 1
    assert text.index(QUEUE_TIP) < eof
    assert text.index(PREPLAN_TIP) < eof
    assert text.index(QUEUE_NEEDLE) < eof
    assert text.index(PREPLAN_NEEDLE) < eof