#Requires -Version 5.1
<#
.SYNOPSIS
  FR #10482: bounded CIM snapshot for bob-worker / tray health (OS, CPU, bob-worker processes).

.DESCRIPTION
  Dots BobBridge when available, then returns Get-BobWorkerSeatHealthCimSnapshot.
  Unbounded Get-CimInstance of Win32_OperatingSystem / Win32_Processor hung unfuxor intake;
  every query here uses -OperationTimeoutSec capped at 5.
#>
[CmdletBinding()]
param(
    [int]$TimeoutSec = 5,
    [string]$LogSite = 'bob-worker-health'
)

$ErrorActionPreference = 'Stop'
$bobRoot = Split-Path $PSScriptRoot -Parent
$psd1 = Join-Path $bobRoot 'tray\src\BobBridge.psd1'
if ((Test-Path -LiteralPath $psd1) -and -not (Get-Command Get-BobWorkerSeatHealthCimSnapshot -ErrorAction SilentlyContinue)) {
    Import-Module -Name $psd1 -Force -ErrorAction SilentlyContinue
}

if (Get-Command Get-BobWorkerSeatHealthCimSnapshot -ErrorAction SilentlyContinue) {
    return Get-BobWorkerSeatHealthCimSnapshot -TimeoutSec $TimeoutSec -LogSite $LogSite
}

# Dot-source fallback when module import fails (sparse installs).
$healthPs1 = Join-Path $bobRoot 'tray\src\Private\Get-BobiverseCimHealth.ps1'
if (Test-Path -LiteralPath $healthPs1) {
    . $healthPs1
    return Get-BobWorkerSeatHealthCimSnapshot -TimeoutSec $TimeoutSec -LogSite $LogSite
}

throw 'FR #10482: Get-BobWorkerSeatHealthCimSnapshot unavailable (missing BobBridge / Get-BobiverseCimHealth.ps1)'