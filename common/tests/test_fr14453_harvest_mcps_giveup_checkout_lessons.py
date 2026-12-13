"""FR #14453: harvest intake in_ens_5c72420d8078 — mcps_on_agent test pins + GIVEUP checkout."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
TIP = "<!-- harvest-tip:intake-in_ens_5c72420d8078 -->"


def test_fr14453_lessons_before_eof_in_harvest_skill():
    text = HARVEST.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert text.count("in_ens_5c72420d8078") == 1
    tip = text.index(TIP)
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert tip < eof
    window = text[tip : eof]
    assert "BOB_MODELS_FIXTURE" in window
    assert "test_fr14277" in window
    assert "FR #14006" in window
    assert "test_fr14006" in window
    assert "not equal to idempotency_key" in window
    assert "dedupe_key equals idempotency_key" not in window
    assert "no-local-git-checkout" in window
    assert "held-digest" in window