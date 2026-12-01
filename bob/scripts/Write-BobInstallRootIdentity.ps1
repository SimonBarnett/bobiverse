#Requires -Version 5.1
<#
.SYNOPSIS
  FR #10552: write install-root MANIFEST.json + provenance.txt from a source commit.
.DESCRIPTION
  Atomic replace of install-root identity only (never tools\ MANIFEST; FR #7300 tray
  identity stays under tools\). Callers pass the live ear source_commit after hotpatch.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$InstallRoot,
    [Parameter(Mandatory = $true)][string]$Commit,
    [string]$Product = 'bob',
    [string]$Builder = 'Write-BobInstallRootIdentity.ps1',
    [string]$Fr = '10552'
)
$ErrorActionPreference = 'Stop'
$sha = ([string]$Commit).Trim()
if (-not $sha) { throw 'Write-BobInstallRootIdentity: Commit is empty' }
if ($sha -notmatch '^[0-9a-fA-F]{7,40}$') {
    throw ("Write-BobInstallRootIdentity: Commit is not a hex SHA: {0}" -f $sha)
}
$root = [IO.Path]::GetFullPath($InstallRoot.TrimEnd('\', '/'))
if (-not (Test-Path -LiteralPath $root)) {
    New-Item -ItemType Directory -Force -Path $root | Out-Null
}
$full = $sha.ToLowerInvariant()
$short = $full.Substring(0, [Math]::Min(7, $full.Length))
$utc = [datetime]::UtcNow.ToString('o')
$manifest = [ordered]@{
    product         = $Product
    source_commit   = $full
    workflow_commit = $full
    short_sha       = $short
    built_utc       = $utc
    builder         = $Builder
    fr              = $Fr
}
$utf8 = New-Object Text.UTF8Encoding $false
$manJson = ($manifest | ConvertTo-Json -Compress) + [Environment]::NewLine
$provText = (
    @(
        "source_commit=$full"
        "workflow_commit=$full"
        "builder=$Builder"
        "fr=$Fr"
        "built_utc=$utc"
    ) -join [Environment]::NewLine
) + [Environment]::NewLine

function Write-AtomicUtf8File {
    param([string]$Path, [string]$Text)
    $dir = Split-Path -Parent $Path
    if ($dir -and -not (Test-Path -LiteralPath $dir)) {
        New-Item -ItemType Directory -Force -Path $dir | Out-Null
    }
    $tmp = $Path + '.tmp'
    [IO.File]::WriteAllText($tmp, $Text, $utf8)
    if (Test-Path -LiteralPath $Path) {
        Remove-Item -LiteralPath $Path -Force
    }
    Move-Item -LiteralPath $tmp -Destination $Path -Force
}

$manPath = Join-Path $root 'MANIFEST.json'
$provPath = Join-Path $root 'provenance.txt'
Write-AtomicUtf8File -Path $manPath -Text $manJson
Write-AtomicUtf8File -Path $provPath -Text $provText
Write-Host ("INFO install-root-identity root={0} short={1} manifest={2}" -f $root, $short, $manPath)
return $manPath