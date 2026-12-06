"""FR #13766: MOVED digest worker_list webhooks tip to bob-troubleshooting (in_ens_4132eaa66722)."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TROUBLE = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-troubleshooting" / "SKILL.md"
HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
TIP = "<!-- harvest-tip:intake-in_ens_4132eaa66722"
NEEDLE = "FR #13654"


def test_fr13766_lesson_contiguous_in_bob_troubleshooting():
    text = TROUBLE.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert text.count("intake-in_ens_4132eaa66722") == 1
    start = text.index(TIP)
    window = text[start : start + max(500, len(NEEDLE) + 120)]
    assert "worker-work" in window
    assert "webhooks" in window.lower()
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert start < eof


def test_fr13766_wrong_book_harvest_absent():
    h = HARVEST.read_text(encoding="utf-8")
    assert "intake-in_ens_4132eaa66722" not in h
    assert NEEDLE not in h