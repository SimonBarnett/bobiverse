"""FR #11684 / #11689: strict-mode DeleteFlag and hidden SCM service."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_deleteflag_null_before_property_read():
    text = (ROOT / "common" / "scripts" / "Bobiverse-Common.ps1").read_text(encoding="utf-8-sig")
    start = text.index("function Test-BobiverseServiceDeletePending")
    body = text[start:text.index("function Wait-BobiverseServiceGone", start)]
    assert "if ($null -eq $prop) { return $false }" in body
    assert ").DeleteFlag" not in body


def test_recover_reads_starttype_only_when_present():
    text = (ROOT / "common" / "scripts" / "Bobiverse-Common.ps1").read_text(encoding="utf-8-sig")
    assert "$svc.PSObject.Properties['StartType']" in text
    assert "[string]$svc.StartType" not in text


def test_hidden_service_key_counts_as_registered():
    native = (ROOT / "common" / "scripts" / "Register-BobiverseNativeOwnProcessService.ps1").read_text(encoding="utf-8-sig")
    start = native.index("function Remove-BobiverseServiceScOnly")
    body = native[start:native.index("function Register-BobiverseNativeOwnProcessService", start)]
    assert "Test-Path -LiteralPath $key" in body
    assert "FR #11689" in body
    assert "KeepService" in body
    assert "Remove-BobiverseServiceScOnly -Name $Name -KeepService" in install
    common = (ROOT / "common" / "scripts" / "Bobiverse-Common.ps1").read_text(encoding="utf-8-sig")
    assert "Get-Process -Name 'airc-service-net'" in common
    assert "SYSTEM\\CurrentControlSet\\Services\\Airc" in common or "Services\\Airc" in common
    assert "sc config existing" in native
    install = (ROOT / "airc" / "scripts" / "Install-AircConsole.ps1").read_text(encoding="utf-8-sig")
    assert "status=hidden" in install or "'hidden'" in install
    assert "not visible to Get-Service" in install
