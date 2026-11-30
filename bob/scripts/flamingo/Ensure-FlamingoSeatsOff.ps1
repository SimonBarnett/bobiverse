#Requires -Version 5.1
<#
.SYNOPSIS
  FR #10775: keep flamingo cloud seats off - never delete run\cloud-seats.disabled.
.DESCRIPTION
  Creates/refreshes install kill-switches, pins bridge and install config seat_target=0,
  and ends bob-cloud-* scheduled tasks when elevated. Safe to run repeatedly (idempotent).
#>
[CmdletBinding()]
param(
    [string]$InstallRoot = '',
    [switch]$Quiet
)

$ErrorActionPreference = 'Stop'
$scriptDir = if ($PSScriptRoot) { $PSScriptRoot } else { Split-Path -Parent $MyInvocation.MyCommand.Path }
$bobScripts = Split-Path -Parent $scriptDir
$common = Join-Path $bobScripts 'Bobiverse-Common.ps1'
if (-not (Test-Path -LiteralPath $common -PathType Leaf)) {
    $common = Join-Path (Split-Path -Parent (Split-Path -Parent $bobScripts)) 'common\scripts\Bobiverse-Common.ps1'
}
. $common

if (-not $InstallRoot) {
    $InstallRoot = $bobScripts
    if (Test-Path -LiteralPath (Join-Path (Split-Path -Parent $bobScripts) 'config') -PathType Container) {
        $InstallRoot = Split-Path -Parent $bobScripts
    }
}
try { $InstallRoot = [IO.Path]::GetFullPath($InstallRoot) } catch { throw "invalid InstallRoot: $InstallRoot" }

function Write-FlamingoSeatsOffInfo {
    param([string]$Message)
    if (-not $Quiet) { Write-Host $Message }
}

function Set-BobiverseJsonSeatTarget {
    param([Parameter(Mandatory)][string]$ConfigPath, [int]$SeatTarget = 0)
    if (-not $ConfigPath -or -not (Test-Path -LiteralPath $ConfigPath -PathType Leaf)) { return $false }
    try {
        $raw = [IO.File]::ReadAllText($ConfigPath)
        $j = $raw | ConvertFrom-Json
        if ($j.PSObject.Properties.Name -contains 'seat_target' -and [int]$j.seat_target -eq $SeatTarget) {
            return $true
        }
        $j.seat_target = $SeatTarget
        $out = $j | ConvertTo-Json -Depth 8 -Compress:$false
        [IO.File]::WriteAllText($ConfigPath, $out, [Text.UTF8Encoding]::new($false))
        return $true
    } catch {
        Write-FlamingoSeatsOffInfo "WARN could not set seat_target on $ConfigPath : $($_.Exception.Message)"
        return $false
    }
}

function Get-BobiverseBridgeConfigCandidates {
    $paths = New-Object System.Collections.Generic.List[string]
    $seen = @{}
    foreach ($root in @([string]$env:BOB_BRIDGE_HOME, (Join-Path $env:USERPROFILE '.grok\bob-bridge'))) {
        if (-not $root -or -not $root.Trim()) { continue }
        try { $root = [IO.Path]::GetFullPath($root) } catch { continue }
        if ($seen[$root]) { continue }
        $seen[$root] = $true
        $cfg = Join-Path $root 'config.json'
        if (Test-Path -LiteralPath $cfg -PathType Leaf) { [void]$paths.Add($cfg) }
    }
    foreach ($extra in @('E:\ai\config.json')) {
        if (Test-Path -LiteralPath $extra -PathType Leaf) { [void]$paths.Add($extra) }
    }
    return @($paths)
}

# CAST IRON: create/refresh markers; never delete the cloud-seats.disabled file.
$runDir = Join-Path $InstallRoot 'run'
$swDir = Join-Path $runDir 'startworker'
New-Item -ItemType Directory -Force -Path $runDir, $swDir | Out-Null

$cloudOff = Join-Path $runDir 'cloud-seats.disabled'
if (-not (Test-Path -LiteralPath $cloudOff -PathType Leaf)) {
    Set-Content -LiteralPath $cloudOff -Value 'CAST IRON flamingo seats-off (FR #10775)' -Encoding utf8
    Write-FlamingoSeatsOffInfo "INFO created $cloudOff"
} else {
    Write-FlamingoSeatsOffInfo "INFO ok $cloudOff (not deleted)"
}

$emptyOnline = Join-Path $swDir 'empty-online.disabled'
if (-not (Test-Path -LiteralPath $emptyOnline -PathType Leaf)) {
    Set-Content -LiteralPath $emptyOnline -Value 'flamingo cloud-only seats-off' -Encoding utf8
    Write-FlamingoSeatsOffInfo "INFO created $emptyOnline"
}

$configDir = Join-Path $InstallRoot 'config'
if (Test-Path -LiteralPath $configDir -PathType Container) {
    $stFile = Join-Path $configDir 'seat_target'
    if (-not (Test-Path -LiteralPath $stFile -PathType Leaf) -or ((Get-Content -LiteralPath $stFile -Raw).Trim() -ne '0')) {
        Set-Content -LiteralPath $stFile -Value '0' -Encoding ascii -NoNewline
        Write-FlamingoSeatsOffInfo "INFO set config\seat_target=0"
    }
}

foreach ($cfg in Get-BobiverseBridgeConfigCandidates) {
    if (Set-BobiverseJsonSeatTarget -ConfigPath $cfg -SeatTarget 0) {
        Write-FlamingoSeatsOffInfo "INFO bridge seat_target=0 -> $cfg"
    }
}

# End/disable cloud schtasks when possible (elev may still be required on some hosts).
foreach ($task in @('bob-cloud-flamingo-cloud1', 'bob-cloud-flamingo-cloud2', 'bob-cloud-flamingo-cloud')) {
  try {
    $null = schtasks.exe /Query /TN $task 2>$null
    if ($LASTEXITCODE -eq 0) {
      $null = schtasks.exe /End /TN $task 2>$null
      $null = schtasks.exe /Change /TN $task /Disable 2>$null
      Write-FlamingoSeatsOffInfo "INFO schtasks disabled $task"
    }
  } catch { }
}

# In-process latch for any caller running under the same session (FR #10771).
[void](Set-BobiverseSeatsOffEarLatch -InstallRoot $InstallRoot)

Write-FlamingoSeatsOffInfo 'INFO Ensure-FlamingoSeatsOff complete'