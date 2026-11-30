"""FR #10783: Start-Bob.ps1 must not bind -LiteralPath without a path (ircBob MissingArgument)."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from repo_layout import ROOT

START_BOB = ROOT / "bob" / "scripts" / "Start-Bob.ps1"
PS = os.environ.get("BOB_TEST_POWERSHELL") or "powershell.exe"


def test_fr10783_bare_literalpath_detector_catches_10759_regression():
    sys.path.insert(0, str(ROOT / "common" / "scripts"))
    import bobiverse_ps1_ascii as mod  # noqa: WPS433

    buggy = "\n".join(
        [
            "$cloudSeatsDisabled = Join-Path $InstallRoot 'run\\cloud-seats.disabled'",
            "if ($pinnedSeatTarget -gt 0) {",
            "    if (Test-Path -LiteralPath  -PathType Leaf) {",
            "        Remove-Item -LiteralPath  -Force -ErrorAction SilentlyContinue",
            "    }",
            "}",
        ]
    )
    hits = mod.find_bare_literalpath_hits(buggy)
    assert hits == [3, 4]
    assert mod.find_bare_literalpath_hits("Test-Path -LiteralPath $cloudSeatsDisabled -PathType Leaf") == []
    assert mod.find_bare_literalpath_hits("Remove-Item -LiteralPath $cloudSeatsDisabled -Force") == []


def test_fr10783_start_bob_has_no_bare_literalpath():
    sys.path.insert(0, str(ROOT / "common" / "scripts"))
    import bobiverse_ps1_ascii as mod  # noqa: WPS433

    text = START_BOB.read_text(encoding="utf-8")
    hits = mod.find_bare_literalpath_hits(text)
    assert not hits, f"Start-Bob.ps1 bare -LiteralPath at lines {hits}"
    assert mod.scan_ps1_bare_literalpath(START_BOB) is None
    # FR #10771: never delete cloud-seats.disabled from Start-Bob.
    assert "Remove-Item -LiteralPath $cloudSeatsDisabled" not in text


@pytest.mark.skipif(shutil.which(PS) is None, reason="powershell.exe missing")
def test_fr10783_start_bob_parses_winps():
    path = str(START_BOB).replace("'", "''")
    cmd = (
        "$errs = $null; "
        "$null = [System.Management.Automation.Language.Parser]::ParseFile("
        f"'{path}', [ref]$null, [ref]$errs); "
        "if ($errs) { $errs | ForEach-Object { $_.ToString() }; exit 2 }; "
        "Write-Output 'PARSE_OK'"
    )
    r = subprocess.run(
        [PS, "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", cmd],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, (r.stdout, r.stderr)
    assert "PARSE_OK" in (r.stdout or "")