"""FR #11258: cutover wait must not count every airc-service-net.exe on the box."""
from __future__ import annotations

from pathlib import Path

from repo_layout import ROOT

CUTOVER = ROOT / "airc" / "scripts" / "Invoke-AircServiceNetFlamingoCutover.ps1"


def _wait_fn_body(text: str) -> str:
    start = text.index("function Wait-ServiceNetRunning")
    end = text.index("function Assert-InterimAircRunning")
    return text[start:end]


def test_fr11258_wait_servicenet_running_scoped_to_service_pid():
    text = CUTOVER.read_text(encoding="utf-8")
    body = _wait_fn_body(text)
    assert "Get-Process -Id $svcPid" in body
    assert "sameImage" not in body
    assert "expected one $ExePath process" not in body


def test_fr11258_staging_service_removed_in_finally():
    text = CUTOVER.read_text(encoding="utf-8")
    assert "INFO finally removed staging" in text
    assert "Remove-BobiverseServiceScOnly -Name $StagingServiceName" in text
    idx = text.rfind("} finally {")
    assert idx > 0, "outer cutover finally block required"
    assert "Remove-BobiverseServiceScOnly -Name $StagingServiceName" in text[idx:]