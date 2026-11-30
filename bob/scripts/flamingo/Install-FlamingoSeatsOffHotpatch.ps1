#Requires -Version 5.1
<#
.SYNOPSIS
  FR #10775: stage durable flamingo seats-off scripts under home\hotpatch\flamingo-seats-off.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$InstallRoot
)

$ErrorActionPreference = 'Stop'
$scriptDir = if ($PSScriptRoot) { $PSScriptRoot } else { Split-Path -Parent $MyInvocation.MyCommand.Path }
$dest = Join-Path $InstallRoot 'home\hotpatch\flamingo-seats-off'
New-Item -ItemType Directory -Force -Path $dest | Out-Null

$bundle = @(
    'Ensure-FlamingoSeatsOff.ps1',
    'Restore-FlamingoSeatsOff.ps1',
    'Restore-FlamingoCloudOnly.ps1',
    'Watch-FlamingoCloudSeats.ps1',
    'Assert-FlamingoSeatsOffHotpatch.ps1'
)
foreach ($leaf in $bundle) {
    $src = Join-Path $scriptDir $leaf
    if (-not (Test-Path -LiteralPath $src -PathType Leaf)) { continue }
    Copy-Item -LiteralPath $src -Destination (Join-Path $dest $leaf) -Force
}

# Back-compat name: seats-off restore only (never the old cloud-only reinvert).
$compat = Join-Path $dest 'Restore-FlamingoCloudOnly.ps1'
if (-not (Test-Path -LiteralPath $compat -PathType Leaf)) {
    Copy-Item -LiteralPath (Join-Path $scriptDir 'Restore-FlamingoSeatsOff.ps1') -Destination $compat -Force
}

$gate = & (Join-Path $scriptDir 'Assert-FlamingoSeatsOffHotpatch.ps1') -InstallRoot $InstallRoot -HotpatchDir $dest
if (-not $gate.Ok) { throw ($gate.Errors -join '; ') }

Write-Host "INFO installed flamingo seats-off hotpatch -> $dest"