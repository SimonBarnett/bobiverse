#Requires -Version 5.1
<#
.SYNOPSIS
  FR #11426: fail unless bob MSI stage exes match producer artifact hashes.

.PARAMETER StageDir
  Pack KeepStage root (bob-* folder).

.PARAMETER ArtifactsJson
  JSON map from Resolve-BobMsiProducerArtifacts.ps1 (producer id -> artifact dir).
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$StageDir,
    [Parameter(Mandatory = $true)][string]$ArtifactsJson,
    [string]$RepoRoot = ''
)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'Bobiverse-Common.ps1')
$stage = [IO.Path]::GetFullPath($StageDir.TrimEnd('\', '/'))
$map = [IO.Path]::GetFullPath($ArtifactsJson.Trim())
if (-not (Test-Path -LiteralPath $stage -PathType Container)) {
    throw "FR #11426 stage missing: $stage"
}
if (-not (Test-Path -LiteralPath $map -PathType Leaf)) {
    throw "FR #11426 artifacts json missing: $map"
}

$root = $RepoRoot
if (-not $root) {
    $root = (Get-BobiverseRepoRoot -ScriptDir $PSScriptRoot)
}
$py = Join-Path $root 'bob\scripts\bob_msi_producer_parity.py'
if (-not (Test-Path -LiteralPath $py)) {
    $py = Join-Path $root 'scripts\bob_msi_producer_parity.py'
}
if (-not (Test-Path -LiteralPath $py)) {
    throw "missing bob_msi_producer_parity.py under repo"
}

& python $py verify-stage --stage $stage --artifacts-json $map
if ($LASTEXITCODE -ne 0) {
    throw "FR #11426 Assert-BobMsiStageProducerParity failed exit=$LASTEXITCODE"
}