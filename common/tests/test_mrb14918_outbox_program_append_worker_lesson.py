"""MRB #14918: MOVED harvest tip in_08d2c4cb — outbox_program_append lesson in bobiverse-bob-worker."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORKER_SKILL = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-worker" / "SKILL.md"
HARVEST_SKILL = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"

TIP = "<!-- harvest-tip:intake-in_08d2c4cb0b4a4aee"
NEEDLE = (
    "append_seat_outbox must use outbox_program_append_refuse_reason "
    "(thinking/multiline only), not full outbox_append_refuse_reason"
)


def test_mrb14918_worker_skill_carries_outbox_program_append_lesson():
    text = WORKER_SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert NEEDLE in text
    start = text.index(NEEDLE)
    window = text[max(0, start - 120) : start + len(NEEDLE) + 80]
    assert "FR #14438" in window
    assert "harvest-lessons-eof" in text[text.index(NEEDLE) :]


def test_mrb14918_harvest_skill_lacks_outbox_program_append_tip():
    """Wrong-book harvest PR #14918 must not land; lesson home is bobiverse-bob-worker."""
    text = HARVEST_SKILL.read_text(encoding="utf-8")
    assert "in_08d2c4cb0b4a4aee" not in text
    assert NEEDLE not in text