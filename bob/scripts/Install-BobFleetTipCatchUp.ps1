#Requires -Version 5.1
<#
.SYNOPSIS
  FR #12193: fleet bob ear/tray/worker tip catch-up (wrapper around Install-FlamingoBobTipCatchUp.ps1).

.DESCRIPTION
  Operator tool for marchhare and other non-flamingo fleet bob installs. Resolves machine id,
  skips flamingo-only Ensure-FlamingoSeatsOff on non-flamingo hosts, and forwards to
  scripts\flamingo\Install-FlamingoBobTipCatchUp.ps1 (FR #10550).

  CAST IRON:
  - Default DryRun when -Install is absent (inherited).
  - Never installs from this cloud/monitor seat onto a remote shop; run on the target box elevated.
  - Before -Install on marchhare-class hosts, ensure a single ircBob/bob-ear child (FETCH_HEAD
    permission denied often means concurrent git fetch vs a second ear process).
#>
[CmdletBinding()]
param(
    [switch]$Install,
    [switch]$DryRun,
    [string]$InstallRoot = '',
    [string]$MachineId = '',
    [string]$EarArtifactDir = '',
    [string]$WorkerArtifactDir = '',
    [string]$TrayArtifactDir = '',
    [string]$EarWorkflowRunId = '',
    [string]$WorkerWorkflowRunId = '',
    [string]$TrayWorkflowRunId = '',
    [string]$Repo = 'SimonBarnett/bobiverse',
    [switch]$SkipEnsureSeatsOff,
    [switch]$SkipEarServiceRestart,
    [switch]$SkipSmokeEar
)

$ErrorActionPreference = 'Stop'

if ($Install -and $DryRun) {
    Write-Output (@{ ok = $false; error = 'refuse_both_Install_and_DryRun'; fr = 12193 } | ConvertTo-Json -Compress)
    exit 2
}

function Resolve-FleetTipMachineId {
    param([string]$Requested)
    if ($Requested -and $Requested.Trim()) {
        return $Requested.Trim().ToLowerInvariant()
    }
    $raw = [string]$env:BOB_MACHINE_ID
    if (-not $raw) { $raw = [string]$env:DIGEST_ID }
    if (-not $raw) { $raw = [string]$env:COMPUTERNAME }
    if (-not $raw) { return 'unknown' }
    return ($raw -replace '[^a-z0-9]+', '').ToLowerInvariant()
}

function Get-FleetTipBobEarProcessCount {
    try {
        $rows = @(Get-CimInstance Win32_Process -Filter "Name='bob-ear.exe'" -OperationTimeoutSec 8 -ErrorAction Stop |
            Select-Object ProcessId)
        return $rows.Count
    } catch {
        return -1
    }
}

$scriptDir = if ($PSScriptRoot) { $PSScriptRoot } else { Split-Path -Parent $MyInvocation.MyCommand.Path }
$inner = Join-Path $scriptDir 'flamingo\Install-FlamingoBobTipCatchUp.ps1'
if (-not (Test-Path -LiteralPath $inner -PathType Leaf)) {
    Write-Output (@{ ok = $false; fr = 12193; error = 'missing_inner_install_flamingo_script'; path = $inner } | ConvertTo-Json -Compress)
    exit 2
}

$mid = Resolve-FleetTipMachineId -Requested $MachineId
$skipFlamingoEnsure = $SkipEnsureSeatsOff -or ($mid -ne 'flamingo')
$earCount = Get-FleetTipBobEarProcessCount

$args = @('-NoProfile', '-File', $inner)
if ($InstallRoot) { $args += @('-InstallRoot', $InstallRoot) }
if ($EarArtifactDir) { $args += @('-EarArtifactDir', $EarArtifactDir) }
if ($WorkerArtifactDir) { $args += @('-WorkerArtifactDir', $WorkerArtifactDir) }
if ($TrayArtifactDir) { $args += @('-TrayArtifactDir', $TrayArtifactDir) }
if ($EarWorkflowRunId) { $args += @('-EarWorkflowRunId', $EarWorkflowRunId) }
if ($WorkerWorkflowRunId) { $args += @('-WorkerWorkflowRunId', $WorkerWorkflowRunId) }
if ($TrayWorkflowRunId) { $args += @('-TrayWorkflowRunId', $TrayWorkflowRunId) }
if ($Repo) { $args += @('-Repo', $Repo) }
if ($skipFlamingoEnsure) { $args += '-SkipEnsureSeatsOff' }
if ($SkipEarServiceRestart) { $args += '-SkipEarServiceRestart' }
if ($SkipSmokeEar) { $args += '-SkipSmokeEar' }
if ($Install) { $args += '-Install' }
elseif ($DryRun) { $args += '-DryRun' }

if (-not $Install -and $earCount -gt 1) {
    Write-Host "WARN FR #12193: bob-ear.exe process_count=$earCount; fix duplicate ear before live -Install"
}

& powershell.exe @args
$code = $LASTEXITCODE
if ($null -eq $code) { $code = 0 }
exit $code