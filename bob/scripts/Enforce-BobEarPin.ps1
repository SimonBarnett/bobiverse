#Requires -Version 5.1
<#
.SYNOPSIS
  FR #10606: restore operator-pinned scripts\bob-ear.exe when hash drifts; seats-off hygiene.
.DESCRIPTION
  Bridge successor to the flamingo BobEarPinEnforce scheduled task (#10606).
  Active only when config\ear-pin.marker exists. Compares live bob-ear.exe SHA-256 to
  marker keys (expected_sha256 or sha256_prefix). On drift, stops ircBob, restores from
  restore_source / restore_dir / scripts\bob-ear.exe.bak, then restarts the service.
  Also disables legacy bob-cloud-* schtasks and stray agent.cmd when the pin is active.
#>
[CmdletBinding()]
param(
    [string]$InstallRoot = '',
    [string]$ServiceName = 'ircBob',
    [switch]$WhatIf
)

$ErrorActionPreference = 'Stop'
$scriptDir = if ($PSScriptRoot) { $PSScriptRoot } else { Split-Path -Parent $MyInvocation.MyCommand.Path }
if (-not $InstallRoot) {
    $InstallRoot = Split-Path -Parent $scriptDir
}
try {
    $InstallRoot = [IO.Path]::GetFullPath($InstallRoot)
} catch {
    throw "invalid InstallRoot: $InstallRoot"
}

$common = Join-Path $scriptDir '..\..\common\scripts\Bobiverse-Common.ps1'
if (-not (Test-Path -LiteralPath $common -PathType Leaf)) {
    $common = Join-Path $InstallRoot 'scripts\Bobiverse-Common.ps1'
}
if (Test-Path -LiteralPath $common -PathType Leaf) { . $common }

$marker = Join-Path $InstallRoot 'config\ear-pin.marker'
if (-not (Test-Path -LiteralPath $marker -PathType Leaf)) {
    Write-Host 'INFO ear-pin-enforce skip reason=no-marker (FR #10606)'
    exit 0
}

$pause = Join-Path $InstallRoot 'config\ear-pin.upgrade-pause'
if (Test-Path -LiteralPath $pause -PathType Leaf) {
    Write-Host 'INFO ear-pin-enforce skip reason=upgrade-pause (FR #10606)'
    exit 0
}

$logDir = Join-Path $InstallRoot 'logs'
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$logPath = Join-Path $logDir 'ear-pin-enforce.log'

function Write-PinLog {
    param([string]$Line)
    $ts = [datetime]::UtcNow.ToString('yyyy-MM-ddTHH:mm:ssZ')
    $row = "$ts $Line"
    Write-Host $row
    try {
        [IO.File]::AppendAllText($logPath, $row + [Environment]::NewLine, [Text.UTF8Encoding]::new($false))
    } catch { }
}

$pyScript = Join-Path $InstallRoot 'scripts\bob_ear_pin_enforce.py'
if (-not (Test-Path -LiteralPath $pyScript -PathType Leaf)) {
    $pyScript = Join-Path $scriptDir '..\..\common\scripts\bob_ear_pin_enforce.py'
}
if (-not (Test-Path -LiteralPath $pyScript -PathType Leaf)) {
    throw "missing bob_ear_pin_enforce.py under install or repo (FR #10606)"
}

$python = 'python'
if (Get-Command Resolve-BobiversePython -ErrorAction SilentlyContinue) {
    try { $python = Resolve-BobiversePython -InstallRoot $InstallRoot -AllowMissing } catch { }
}
if (-not $python) { $python = 'python' }

$env:BOB_INSTALL_ROOT = $InstallRoot
$pyDir = Split-Path -Parent $pyScript
if ($pyDir) {
    $env:PYTHONPATH = if ($env:PYTHONPATH) { "$pyDir;$($env:PYTHONPATH)" } else { $pyDir }
}
$json = & $python $pyScript $InstallRoot
if (-not $json) { throw 'ear pin check returned empty json (FR #10606)' }
$check = $json | ConvertFrom-Json
$live = [string]$check.live_sha256
Write-PinLog ("check pin_active={0} matched={1} live={2}" -f $check.pin_active, $check.matched, $live)

$machine = ''
if ($env:BOB_MACHINE_ID) { $machine = [string]$env:BOB_MACHINE_ID }
if (-not $machine.Trim()) {
    $machine = ($env:COMPUTERNAME -replace '[^A-Za-z0-9_-]+', '-').Trim('-_').ToLowerInvariant()
}
try {
    & $python $pyScript $InstallRoot hygiene $machine | Out-Null
} catch {
    Write-PinLog ("WARN hygiene: {0}" -f $_.Exception.Message)
}

if ($check.matched) {
    exit 0
}

$restore = [string]$check.restore_source
if (-not $restore.Trim()) {
    Write-PinLog 'WARN drift restore_source=missing — not overwriting ear (FR #10606)'
    exit 2
}
try {
    $restore = [IO.Path]::GetFullPath($restore)
} catch {
    Write-PinLog "WARN drift restore_source=invalid path=$restore"
    exit 2
}
if (-not (Test-Path -LiteralPath $restore -PathType Leaf)) {
    Write-PinLog "WARN drift restore_source=absent path=$restore"
    exit 2
}

$dest = Join-Path $InstallRoot 'scripts\bob-ear.exe'
if ($WhatIf) {
    Write-PinLog "DRY drift would_restore=$restore dest=$dest"
    exit 0
}

$wasRunning = $false
try {
    $svc = Get-Service -Name $ServiceName -ErrorAction Stop
    $wasRunning = ($svc.Status -eq 'Running')
    if ($wasRunning) {
        Write-PinLog "INFO stop-service $ServiceName"
        Stop-Service -Name $ServiceName -Force -ErrorAction Stop
    }
} catch {
    Write-PinLog ("WARN stop-service: {0}" -f $_.Exception.Message)
}

$driftDir = Join-Path $InstallRoot ('_drift_ear_{0}' -f [datetime]::UtcNow.ToString('yyyyMMdd-HHmmss'))
New-Item -ItemType Directory -Force -Path $driftDir | Out-Null
if (Test-Path -LiteralPath $dest -PathType Leaf) {
    Copy-Item -LiteralPath $dest -Destination (Join-Path $driftDir 'bob-ear.exe') -Force
}
Copy-Item -LiteralPath $restore -Destination $dest -Force
$newHash = (Get-FileHash -LiteralPath $dest -Algorithm SHA256).Hash
Write-PinLog "RESTORED source=$restore sha256=$newHash"

if ($wasRunning) {
    try {
        Start-Service -Name $ServiceName -ErrorAction Stop
        Write-PinLog "INFO start-service $ServiceName"
    } catch {
        Write-PinLog ("WARN start-service: {0}" -f $_.Exception.Message)
        exit 3
    }
}
exit 0