"""MRB #10696 pin: bob-ear hash pin + seats-off !startworker gap (harvest lesson)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
NEEDLE = (
    "Every cycle hash bob-ear; new tip hashes (7D4647A1/2F22089F) replace pin under live service "
    "--- restore suppress bak; seat_target=0 must also block !startworker not only cloud-worker"
)


def test_mrb10696_bob_ear_hash_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert NEEDLE in text
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.index(NEEDLE) < eof