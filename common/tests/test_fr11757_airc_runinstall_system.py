"""FR #11757: airc RunInstall must be LocalSystem so sc config can open the hidden service."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_airc_runinstall_impersonate_no():
    text = (ROOT / "common" / "scripts" / "Pack-BobiverseRelease.ps1").read_text(encoding="utf-8-sig")
    assert "$runInstallImpersonate = if ($Name -eq 'airc') { 'no' } else { 'yes' }" in text
    assert 'Impersonate="$runInstallImpersonate"' in text
    assert 'Impersonate="yes" Return="check"' not in text
