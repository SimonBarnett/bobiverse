#Requires -Version 5.1
<#
.SYNOPSIS
  FR #10775: legacy flamingo restore name - always seats-OFF (never the old cloud-only reinvert).
.DESCRIPTION
  Hotpatch copies deleted run\cloud-seats.disabled and set seat_target=2. This script only delegates to
  Ensure-FlamingoSeatsOff.ps1 so operators and scheduled tasks cannot reopen cloud seats by mistake.
#>
[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [string]$InstallRoot = '',
    [string]$MachineId = 'flamingo',
    [string[]]$ExtraConfigPath = @(),
    [switch]$WhatIf
)

Write-Warning 'FR #10775: Restore-FlamingoCloudOnly.ps1 is seats-off only; use Ensure-FlamingoSeatsOff.ps1 explicitly.'

$ensure = Join-Path $PSScriptRoot 'Ensure-FlamingoSeatsOff.ps1'
if (-not (Test-Path -LiteralPath $ensure -PathType Leaf)) { throw "missing $ensure" }

$splat = @{
    InstallRoot       = $InstallRoot
    MachineId         = $MachineId
    ExtraConfigPath   = $ExtraConfigPath
}
if ($WhatIf) { $splat['WhatIf'] = $true }
& $ensure @splat
