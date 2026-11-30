#Requires -Version 5.1
<#
.SYNOPSIS
  FR #10775: monitor flamingo — recreate seats-off kill-switches when they drift (inverse of old cloud-only watch).
#>
[CmdletBinding()]
param(
    [string]$InstallRoot = '',
    [int]$IntervalSec = 300
)

$ErrorActionPreference = 'Stop'
$scriptDir = if ($PSScriptRoot) { $PSScriptRoot } else { Split-Path -Parent $MyInvocation.MyCommand.Path }
$ensure = Join-Path $scriptDir 'Ensure-FlamingoSeatsOff.ps1'

function Invoke-FlamingoSeatsOffPass {
    param([string]$Root)
    $marker = Join-Path $Root 'run\cloud-seats.disabled'
    if (-not (Test-Path -LiteralPath $marker -PathType Leaf)) {
        Write-Host 'WARN cloud-seats.disabled missing — Ensure-FlamingoSeatsOff'
    }
    & $ensure -InstallRoot $Root
}

if ($IntervalSec -le 0) {
    Invoke-FlamingoSeatsOffPass -Root $InstallRoot
    exit 0
}

if (-not $InstallRoot) {
    $InstallRoot = Split-Path -Parent (Split-Path -Parent $scriptDir)
}

while ($true) {
    try { Invoke-FlamingoSeatsOffPass -Root $InstallRoot } catch { Write-Warning $_.Exception.Message }
    Start-Sleep -Seconds $IntervalSec
}