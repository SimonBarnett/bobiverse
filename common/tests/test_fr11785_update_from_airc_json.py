"""FR #11785: fleet install must honor airc.json update before defaulting to on."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_json_update_before_fleet_default_on():
    text = (ROOT / "airc" / "scripts" / "Install-Airc.ps1").read_text(encoding="utf-8-sig")
    honor = "([string]$priorCap.update).Trim().ToLowerInvariant() -in @('off', 'on')"
    default = "} else { $resolvedUpdate = 'on' }"
    assert honor in text
    assert "FR #11785" in text
    assert text.index(honor) < text.index(default)
