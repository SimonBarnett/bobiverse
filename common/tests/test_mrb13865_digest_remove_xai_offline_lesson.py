"""MRB #13865: MOVED digest-remove/xAI-offline tip to bob-troubleshooting (in_ens_6f05ecb6fc10)."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TROUBLE = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-troubleshooting" / "SKILL.md"
HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
TIP = "<!-- harvest-tip:intake-in_ens_6f05ecb6fc10"
NEEDLE = "digest remove for a nick that reconcile still lists as here"


def test_mrb13865_lesson_contiguous_in_bob_troubleshooting():
    text = TROUBLE.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert text.count("intake-in_ens_6f05ecb6fc10") == 1
    start = text.index(TIP)
    window = text[start : start + max(500, len(NEEDLE) + 120)]
    assert NEEDLE in window
    assert "session finally block" in window
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert start < eof


def test_mrb13865_wrong_book_harvest_absent():
    h = HARVEST.read_text(encoding="utf-8")
    assert "intake-in_ens_6f05ecb6fc10" not in h
    assert NEEDLE not in h