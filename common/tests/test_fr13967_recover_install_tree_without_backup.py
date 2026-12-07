"""FR #13967: absent service with no updater backup recovers from live install tree."""
from __future__ import annotations

import subprocess
from pathlib import Path

from repo_layout import ROOT

COMMON = ROOT / "common" / "scripts"


def _ps(script: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
        capture_output=True,
        text=True,
        timeout=120,
    )


def test_sources_state_dir_and_install_tree_recover_marker():
    text = (COMMON / "Bobiverse-Common.ps1").read_text(encoding="utf-8-sig")
    assert "function Get-BobiverseUpdateStateDir" in text
    assert "bobiverse\\update\\{0}" in text or "bobiverse\\update\\" in text
    assert "function Invoke-BobiverseReregisterServiceFromInstallRoot" in text
    assert "recover-install-tree service=" in text
    assert "FR #13967" in text
    upd = (COMMON / "Update-BobiverseService.ps1").read_text(encoding="utf-8-sig")
    assert "-StateDir $StateDir" in upd


def test_absent_service_reregisters_from_install_root_without_backup(tmp_path: Path):
    install = tmp_path / "airc"
    scripts = install / "scripts"
    scripts.mkdir(parents=True)
    (install / "VERSION").write_text("1.0.1\n", encoding="ascii")
    # Minimal Install-Airc stub: flip probe to registered.
    (scripts / "Install-Airc.ps1").write_text(
        '$global:BobTestPresent = $true\n',
        encoding="ascii",
    )
    reported = tmp_path / "reported.txt"
    ps = r"""
$ErrorActionPreference = 'Stop'
. '{common}'
$script:present = $false
$probe = {{ param($Name) if ($global:BobTestPresent) {{ [pscustomobject]@{{ Status = 'Running' }} }} else {{ $null }} }}
$reg = {{ param($Tree, $Root) $global:BobTestPresent = $true }}
$start = {{ param($Name) $global:BobTestPresent = $true }}
$report = {{ param($Name, $Detail) Set-Content -LiteralPath '{reported}' -Value $Detail -Encoding ascii }}
$ok = Restore-BobiverseServiceAfterFailedInstall -ServiceName 'Airc' -Product airc -Why 'apply-finally-heal' `
    -InstallRoot '{install}' -BackupDir '{missing}' -ServiceProbe $probe -RegisterFromBackup $reg -StartService $start -ReportFailure $report
if (-not $ok) {{ throw 'expected recover from install tree' }}
Write-Output 'INSTALL-TREE-OK'
""".format(
        common=str(COMMON / "Bobiverse-Common.ps1"),
        reported=str(reported),
        install=str(install),
        missing=str(tmp_path / "no-backup"),
    )
    run = _ps(ps)
    assert run.returncode == 0, run.stdout + run.stderr
    assert "INSTALL-TREE-OK" in run.stdout
    assert not reported.exists()