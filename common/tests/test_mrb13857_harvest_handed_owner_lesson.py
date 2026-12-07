"""MRB #13857: HandedOwner QUIT release lesson in harvest; bob ear bullet MOVED off harvest."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
TIP = "<!-- harvest-tip:intake-in_ens_8efdfc9bb89f"
NEEDLE = "ReleaseHandedForDepartedNick"


def test_mrb13857_handed_owner_lesson_contiguous():
    text = HARVEST.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert text.count("intake-in_ens_8efdfc9bb89f") == 1
    start = text.index(TIP)
    window = text[start : start + max(400, len(NEEDLE) + 80)]
    assert "HandedOwner" in window
    assert NEEDLE in window
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert start < eof


def test_mrb13857_wrong_book_bob_reconcile_absent_from_harvest():
    text = HARVEST.read_text(encoding="utf-8")
    assert "FR #13850 adds idle worker-upsert" not in text
    assert "idle worker-upsert fallback" not in text