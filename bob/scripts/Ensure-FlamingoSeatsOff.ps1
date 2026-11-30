#Requires -Version 5.1
<#
.SYNOPSIS
  FR #10775: durable flamingo seats-off - install kill-switches + bridge seat_target=0; never delete cloud-seats.disabled.
.NOTES
  Replaces machine hotpatch Restore-FlamingoCloudOnly.ps1 that removed markers and copied inverted Start-Bob.
  NSSM BOB_SEAT_TARGET / schtasks bob-cloud-* still need elevation; Start-Bob latch clamps in-process env on restart.
#>
[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [string]$InstallRoot = '',
    [string]$MachineId = 'flamingo',
    [string[]]$ExtraConfigPath = @(),
    [switch]$WhatIf
)

$ErrorActionPreference = 'Stop'
$scriptDir = if ($PSScriptRoot) { $PSScriptRoot } else { Split-Path -Parent $MyInvocation.MyCommand.Path }
. (Join-Path $scriptDir 'Bobiverse-Common.ps1')

if (-not $InstallRoot) { $InstallRoot = Split-Path -Parent $scriptDir }
try { $InstallRoot = [IO.Path]::GetFullPath($InstallRoot) } catch { throw "invalid InstallRoot '$InstallRoot'" }

$extra = @($ExtraConfigPath)
foreach ($rel in @('config\config.json')) {
    $p = Join-Path $InstallRoot $rel
    if (Test-Path -LiteralPath $p -PathType Leaf) { $extra += $p }
}

$actions = Ensure-BobiverseSeatsOffInstall -InstallRoot $InstallRoot -ExtraConfigPaths $extra -WhatIf:$WhatIf
foreach ($line in $actions) { Write-Host "INFO ensure-seats-off $line" }

if (-not $WhatIf) {
    try {
        $py = Resolve-BobiversePython -InstallRoot $InstallRoot -AllowMissing
    } catch { $py = '' }
    if ($py) {
        $ear = Join-Path $scriptDir 'ear_cloud_workers.py'
        if (Test-Path -LiteralPath $ear -PathType Leaf) {
            $code = @"
import sys
from pathlib import Path
root = Path(r'$($InstallRoot.Replace("'", "''"))')
sys.path.insert(0, str(Path(r'$($scriptDir.Replace("'", "''"))')))
import ear_cloud_workers as ecw
def _log(msg):
    print(msg, flush=True)
ecw.disable_cloud_scheduled_tasks('$($MachineId.Replace("'", "''"))', _log)
"@
            & $py -c $code
        }
    } else {
        Write-Host 'WARN ensure-seats-off: python missing; skipped bob-cloud-* schtasks disable (elevate)'
    }
} else {
    Write-Host "INFO ensure-seats-off would-disable schtasks bob-cloud-$MachineId-*"
}

if (Test-BobiverseIsAdmin) {
    Write-Host 'INFO ensure-seats-off: admin token - optional NSSM BOB_SEAT_TARGET=0 still manual (Set-NssmBobSeatsOff.ps1 when added)'
} else {
    Write-Host 'INFO ensure-seats-off: non-admin - NSSM seat pin unchanged; kill-switch + latch apply on ircBob restart'
}

Write-Host "INFO ensure-seats-off done install=$InstallRoot actions=$($actions.Count)"
