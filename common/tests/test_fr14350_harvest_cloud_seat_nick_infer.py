"""FR #14350: Invoke-BobiverseHarvest infers seat nick from cloud-seats paths."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HARVEST_PS1 = ROOT / "common" / "scripts" / "Invoke-BobiverseHarvest.ps1"


def test_fr14350_harvest_ps1_cloud_seats_nick_fallback():
    text = HARVEST_PS1.read_text(encoding="utf-8")
    assert "FR #14350" in text
    idx = text.index("FR #14350")
    window = text[idx : idx + 700]
    assert "cloud-seats" in window.lower()
    assert "BOB_OUTBOX" in window
    assert "ToLowerInvariant()" in window
    assert "Get-Location" in window