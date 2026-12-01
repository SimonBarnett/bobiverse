#Requires -Version 5.1
<#
.SYNOPSIS
  FR #10552: refresh install-root MANIFEST/provenance from scripts\provenance.txt (ear).
.DESCRIPTION
  Reads source_commit= from the live ear provenance beside bob-ear.exe. No-op when
  absent. Optionally accepts -Commit to pin an explicit SHA (Install-BobEarExe callers).
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$InstallRoot,
    [string]$Commit = '',
    [string]$Builder = 'Sync-BobInstallRootIdentityFromEar.ps1'
)
$ErrorActionPreference = 'Stop'
$root = [IO.Path]::GetFullPath($InstallRoot.TrimEnd('\', '/'))
$sha = ([string]$Commit).Trim()
if (-not $sha) {
    $prov = Join-Path $root 'scripts\provenance.txt'
    if (-not (Test-Path -LiteralPath $prov -PathType Leaf)) {
        Write-Host 'INFO install-root-identity skip (no scripts\provenance.txt)'
        return
    }
    foreach ($line in Get-Content -LiteralPath $prov -ErrorAction Stop) {
        $t = [string]$line
        if ($t -match '^\s*source_commit\s*=\s*([0-9a-fA-F]{7,40})\s*$') {
            $sha = $Matches[1]
            break
        }
    }
}
if (-not $sha) {
    Write-Host 'WARN install-root-identity skip (provenance missing source_commit)'
    return
}
$writer = Join-Path $PSScriptRoot 'Write-BobInstallRootIdentity.ps1'
if (-not (Test-Path -LiteralPath $writer)) {
    $writer = Join-Path $root 'scripts\Write-BobInstallRootIdentity.ps1'
}
if (-not (Test-Path -LiteralPath $writer)) {
    throw "missing Write-BobInstallRootIdentity.ps1 (FR #10552)"
}
& $writer -InstallRoot $root -Commit $sha -Builder $Builder -Fr '10552' | Out-Null