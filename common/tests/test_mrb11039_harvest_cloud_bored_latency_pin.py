"""MRB #11039 pin: cloud shop bored-latency heal lesson stays contiguous."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"
NEEDLE = (
    "heal_bored_latency recycle_skipped:no_machine on marchhare-cloudN: "
    "_seat_machine_id in enqueue_recycleseat_shop_only and marchhare-cloudN "
    "stall keys in _bored_latency_stable_key"
)
TIP = "<!-- harvest-tip:intake-in_019e46866ec7418a -->"


def test_mrb11039_cloud_bored_latency_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert NEEDLE in text
    assert text.count(NEEDLE) == 1
    assert text.index(TIP) < eof
    assert text.index(NEEDLE) < eof