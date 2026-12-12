#Requires -Version 5.1
<#
.SYNOPSIS
  Publish seat-worker-host.exe and MEF worker plugins into <OutDir>/seat-worker-host/.
#>
[CmdletBinding()]
param(
    [string]$RepoRoot = '',
    [Parameter(Mandatory = $true)][string]$OutDir,
    [string]$Dotnet = '',
    [string]$Configuration = 'Release',
    [string]$Runtime = 'win-x64'
)
$ErrorActionPreference = 'Stop'
$cm = Join-Path $PSScriptRoot 'Bobiverse-Common.ps1'
if (-not (Test-Path -LiteralPath $cm)) {
    $cm = Join-Path (Split-Path -Parent (Split-Path -Parent $PSScriptRoot)) 'common\scripts\Bobiverse-Common.ps1'
}
. $cm
if (-not $RepoRoot) { $RepoRoot = Get-BobiverseRepoRoot -ScriptDir $PSScriptRoot }

function Resolve-Proj([string]$Rel) {
    $proj = Get-BobiverseRepoPath -Root $RepoRoot -Rel $Rel
    if (-not $proj -or -not (Test-Path -LiteralPath $proj)) {
        $proj = Join-Path $RepoRoot ($Rel -replace '/', '\')
    }
    if (-not (Test-Path -LiteralPath $proj)) { throw "missing $Rel" }
    return $proj
}

if (-not $Dotnet) {
    foreach ($c in @(
            (Get-Command dotnet.exe -ErrorAction SilentlyContinue).Source,
            'D:\dotnet\dotnet.exe',
            (Join-Path ${env:ProgramFiles} 'dotnet\dotnet.exe')
        )) {
        if ($c -and (Test-Path -LiteralPath $c)) { $Dotnet = $c; break }
    }
}
if (-not $Dotnet) { throw 'dotnet.exe not found (.NET 8 SDK required)' }

$hostProj = Resolve-Proj 'bob\dotnet\SeatWorker.Host\Bobiverse.SeatWorker.Host.csproj'
$cursorProj = Resolve-Proj 'bob\dotnet\SeatWorker.CloudCursor\Bobiverse.SeatWorker.CloudCursor.csproj'
$publishDir = Join-Path $OutDir 'seat-worker-host'
$workersDir = Join-Path $publishDir 'workers'
if (Test-Path -LiteralPath $publishDir) { Remove-Item -LiteralPath $publishDir -Recurse -Force }
New-Item -ItemType Directory -Force -Path $workersDir | Out-Null

function Invoke-Dotnet([string[]]$argv) {
    & $Dotnet @argv
    if ($LASTEXITCODE -ne 0) { throw "dotnet failed exit $LASTEXITCODE" }
}

Invoke-Dotnet @(
    'publish', $hostProj,
    '-c', $Configuration,
    '-r', $Runtime,
    '--self-contained', 'true',
    '-o', $publishDir,
    '-p:PublishSingleFile=false'
)
Invoke-Dotnet @(
    'publish', $cursorProj,
    '-c', $Configuration,
    '-r', $Runtime,
    '--self-contained', 'false',
    '-o', $workersDir,
    '-p:PublishSingleFile=false'
)
$exe = Join-Path $publishDir 'seat-worker-host.exe'
if (-not (Test-Path -LiteralPath $exe)) { throw "missing seat-worker-host.exe" }
Write-Output $exe