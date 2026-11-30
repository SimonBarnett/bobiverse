"""Hostile pin MRB #10718: public 502 is BobWebhooks on :7700, not the chair."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-troubleshooting" / "SKILL.md"


def test_mrb10718_troubleshooting_pins_public_502_webhooks():
    text = SKILL.read_text(encoding="utf-8")
    assert text.endswith("\n")
    assert not text.startswith("\ufeff")
    assert "BobWebhooks" in text
    assert "127.0.0.1:7700" in text or "127.0.0.1:7700" in text.replace(" ", "")
    assert "7701" in text
    assert "ircJeeves" in text
    assert "502" in text
    assert "Chair work must not stop" in text or "must not stop" in text and "BobWebhooks" in text
    assert "405" in text