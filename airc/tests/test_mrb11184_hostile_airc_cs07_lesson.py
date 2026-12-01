"""Hostile pin: CS-07 MRB lesson lives in bobiverse-airc SKILL (not harvest/SKILL.md)."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "airc" / ".grok" / "skills" / "bobiverse-airc" / "SKILL.md"


def test_airc_cs07_lesson_contiguous_in_product_skill():
    text = SKILL.read_text(encoding="utf-8")
    needle = (
        "AIRC-CS-07 MRB: prefer airc-service-net in Install-AircConsole when staged; "
        "Pack-BobiverseRelease runs Build-AircServiceNet.ps1"
    )
    assert needle in text, "CS-07 harvest lesson must sit in bobiverse-airc SKILL.md"