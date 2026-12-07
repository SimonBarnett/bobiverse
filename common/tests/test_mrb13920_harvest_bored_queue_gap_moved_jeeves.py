"""MRB #13920: bored empty queue-gap lesson MOVED from harvest to jeeves-troubleshooting."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
JEEVES = ROOT / "jeeves" / ".grok" / "skills" / "bobiverse-jeeves-troubleshooting" / "SKILL.md"

TIP = "<!-- harvest-tip:intake-in_ens_bb97e1487199 -->"
NEEDLE = (
    "if open focus issues are missing from queue.unaccepted, !resync then !assign"
)


def test_mrb13920_lesson_in_jeeves_troubleshooting_skill():
    text = JEEVES.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert text.count(TIP) == 1
    start = text.index(TIP)
    window = text[start : start + max(320, len(NEEDLE) + 64)]
    assert NEEDLE in window


def test_mrb13920_harvest_skill_lacks_bored_queue_gap_tip():
    text = HARVEST.read_text(encoding="utf-8")
    assert TIP not in text
    assert "queue.unaccepted, !resync then !assign" not in text