#Requires -Version 5.1
<#
.SYNOPSIS
  Install BOBAIRC_SEND.w on a Priority host (FR #14732).
.DESCRIPTION
  Copies airc/priority-dbi/BOBAIRC_SEND.w into the Priority system procedures folder.
  Operator runs WINDBI ACTIVATE on the copied procedure after copy.
#>
[CmdletBinding()]
param(
    [string]$InstallRoot = '',
    [Parameter(Mandatory = $true)]
    [string]$PriorityRoot,
    [string]$DestSubDir = 'procedures',
    [switch]$WhatIf
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$here = $PSScriptRoot
$common = Join-Path (Split-Path $here -Parent) '..\common\scripts\Bobiverse-Common.ps1'
$common = [IO.Path]::GetFullPath($common)
if (-not (Test-Path -LiteralPath $common)) {
    throw "missing Bobiverse-Common.ps1 at $common"
}
. $common

if (-not $InstallRoot.Trim()) {
    $InstallRoot = Split-Path $here -Parent
}
$InstallRoot = [IO.Path]::GetFullPath($InstallRoot)

$src = Join-Path $InstallRoot 'priority-dbi\BOBAIRC_SEND.w'
if (-not (Test-Path -LiteralPath $src)) {
    throw "BOBAIRC_SEND.w not found under $InstallRoot\priority-dbi"
}

$priorityRoot = $PriorityRoot.Trim().TrimEnd('\')
if (-not (Test-Path -LiteralPath $priorityRoot)) {
    throw "PriorityRoot not found: $priorityRoot"
}

$destDir = Join-Path $priorityRoot $DestSubDir
$dest = Join-Path $destDir 'BOBAIRC_SEND.w'

if ($WhatIf) {
    Write-Host "WHATIF copy $src -> $dest"
    Write-Host 'WHATIF operator: WINDBI ACTIVATE procedure BOBAIRC_SEND from copied source'
    return
}

New-Item -ItemType Directory -Force -Path $destDir | Out-Null
Copy-Item -LiteralPath $src -Destination $dest -Force
$postSrc = Join-Path $InstallRoot 'priority-dbi\BOBAIRC_SEND_POST.w'
$postDest = Join-Path $destDir 'BOBAIRC_SEND_POST.w'
if (Test-Path -LiteralPath $postSrc) {
    Copy-Item -LiteralPath $postSrc -Destination $postDest -Force
    Write-Host "INFO installed BOBAIRC_SEND_POST.w at $postDest"
}
Write-Host "INFO installed BOBAIRC_SEND.w at $dest"
Write-Host 'INFO next: in WINDBI run ACTIVATE on BOBAIRC_SEND_POST then BOBAIRC_SEND on this Priority installation'

$manifestDir = Join-Path $InstallRoot 'config'
New-Item -ItemType Directory -Force -Path $manifestDir | Out-Null
$manifest = @{
    product      = 'airc'
    component    = 'priority-dbi-send'
    source       = $src
    installed_at = $dest
    installed_on = (Get-Date).ToUniversalTime().ToString('o')
} | ConvertTo-Json -Compress
$manifestPath = Join-Path $manifestDir 'airc-priority-dbi-send.json'
$writer = Join-Path (Split-Path $common -Parent) 'Write-BobiverseUtf8NoBom.ps1'
& $writer -Path $manifestPath -Value $manifest
$sql = Join-Path $InstallRoot 'priority-dbi\BOBAIRC_SEND_QUEUE.sql'
if (Test-Path -LiteralPath $sql) {
    Write-Host "INFO apply queue table from $sql on the Priority system database before first run"
}