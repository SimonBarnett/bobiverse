"""MRB #13860: MOVED xAI weekly auth expired tip to bob-troubleshooting (in_ens_f1944255ba06)."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TROUBLE = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-troubleshooting" / "SKILL.md"
HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
TIP = "<!-- harvest-tip:intake-in_ens_f1944255ba06"
NEEDLE = "auth.json login is expired is a dead xAI refresh token"


def test_mrb13860_lesson_contiguous_in_bob_troubleshooting():
    text = TROUBLE.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert text.count("intake-in_ens_f1944255ba06") == 1
    start = text.index(TIP)
    window = text[start : start + max(400, len(NEEDLE) + 80)]
    assert NEEDLE in window
    assert "digest_xai_weekly null" in window
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert start < eof


def test_mrb13860_wrong_book_harvest_absent():
    h = HARVEST.read_text(encoding="utf-8")
    assert "intake-in_ens_f1944255ba06" not in h
    assert NEEDLE not in h