"""FR #10475: harvest routes tray HealEngine lessons to bobiverse-bob-troubleshooting."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "common" / "scripts"))
import intake  # noqa: E402


def test_fr10475_infer_healengine_troubleshooting():
    summary = "HealEngine storm after tip tray reload; playbook for bob-tray watchdog"
    book = intake.infer_skill_book_from_text(summary=summary)
    assert book == "bobiverse-bob-troubleshooting"
    soft = intake.infer_soft_harvest_override(summary=summary)
    assert soft == "bobiverse-bob-troubleshooting"
    resolved, path = intake.resolve_skill_book(
        skill_book="harvest", title="harvest tip", body=summary, repo="SimonBarnett/bobiverse"
    )
    assert resolved == "bobiverse-bob-troubleshooting"
    assert path.endswith("bobiverse-bob-troubleshooting/SKILL.md")


def test_fr10475_invoke_harvest_ps1_pins():
    text = (ROOT / "common" / "scripts" / "Invoke-BobiverseHarvest.ps1").read_text(
        encoding="utf-8-sig"
    )
    assert "FR #10475" in text
    assert "bobiverse-bob-troubleshooting" in text