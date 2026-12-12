"""MRB #14467: pin FR #14006 dedupe test-pin MOVED lesson (intake in_ens_579da0b7916f)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MRB_SKILL = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"
HARVEST_SKILL = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"

TIP = "<!-- harvest-tip:intake-in_ens_579da0b7916f MOVED from harvest PR #14467 -->"
NEEDLE = "still asserts `dedupe_key==idempotency_key` after FR #14006"


def test_mrb14467_moved_fr14006_dedupe_pin_lesson_contiguous():
    text = MRB_SKILL.read_text(encoding="utf-8")
    assert TIP in text
    start = text.index(TIP)
    window = text[start : start + 520]
    assert NEEDLE in window
    assert "test_fr14006_cloud_seat_receipt_hygiene.py" in window


def test_mrb14467_harvest_skill_lacks_fr14006_dedupe_pin_tip():
    text = HARVEST_SKILL.read_text(encoding="utf-8")
    assert "in_ens_579da0b7916f" not in text
    assert NEEDLE not in text
