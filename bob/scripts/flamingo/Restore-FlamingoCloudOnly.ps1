#Requires -Version 5.1
<#
.SYNOPSIS
  FR #10775: compat shim — "Restore-FlamingoCloudOnly" now enforces seats OFF (not cloud-only pin).
.NOTES
  Replaces the legacy hotpatch script that deleted cloud-seats.disabled. Forwards to Restore-FlamingoSeatsOff.ps1.
#>
[CmdletBinding()]
param([string]$InstallRoot = '')

$ErrorActionPreference = 'Stop'
$scriptDir = if ($PSScriptRoot) { $PSScriptRoot } else { Split-Path -Parent $MyInvocation.MyCommand.Path }
& (Join-Path $scriptDir 'Restore-FlamingoSeatsOff.ps1') -InstallRoot $InstallRoot