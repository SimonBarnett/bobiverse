#Requires -Version 5.1
<#
.SYNOPSIS
  FR #10775: durable replacement for legacy Restore-FlamingoCloudOnly.ps1 (seats OFF, not cloud-only pin).
.NOTES
  Legacy hotpatch under home\hotpatch\flamingo-cloud-only-pin deleted cloud-seats.disabled and pinned seats on.
  This script never removes kill-switch markers and does not copy inverted Start-Bob sidecars.
#>
[CmdletBinding()]
param(
    [string]$InstallRoot = ''
)

$ErrorActionPreference = 'Stop'
$scriptDir = if ($PSScriptRoot) { $PSScriptRoot } else { Split-Path -Parent $MyInvocation.MyCommand.Path }
$bobScripts = Split-Path -Parent $scriptDir
if (-not $InstallRoot) { $InstallRoot = Split-Path -Parent $bobScripts }

$legacy = Join-Path $InstallRoot 'home\hotpatch\flamingo-cloud-only-pin'
$legacyDisabled = "$legacy.DISABLED"
if (Test-Path -LiteralPath $legacy -PathType Container) {
    Write-Warning "legacy hotpatch still present: $legacy - rename to .DISABLED and use flamingo-seats-off bundle"
}
if (Test-Path -LiteralPath $legacyDisabled -PathType Container) {
    Write-Host "INFO legacy cloud-only-pin disabled at $legacyDisabled"
}

& (Join-Path $scriptDir 'Ensure-FlamingoSeatsOff.ps1') -InstallRoot $InstallRoot