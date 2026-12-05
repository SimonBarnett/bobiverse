#Requires -Version 5.1
<#
.SYNOPSIS
  Publish the net8 Bob ear (bob-ear.exe) and its MEF command and seat plugins.
.DESCRIPTION
  Product version is 4.0.0 unless -Version is passed. Uses dotnet publish, not csc.
  The host project is published on its own. Command and seat plugins are published
  into the same folder afterwards because the host must not ProjectReference them.
.OUTPUTS
  Full path of the published bob-ear.exe.
#>
[CmdletBinding()]
param(
    [string]$RepoRoot = '',
    [Parameter(Mandatory = $true)][string]$OutDir,
    [string]$Dotnet = '',
    [string]$Version = '4.0.0',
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
if ($Version -ne '4.0.0' -and $Version -notmatch '^\d+\.\d+\.\d+$') {
    throw "Version must be x.y.z (got $Version)"
}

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

$publishDir = Join-Path $OutDir 'ear-net-publish'
if (Test-Path -LiteralPath $publishDir) { Remove-Item -LiteralPath $publishDir -Recurse -Force }
New-Item -ItemType Directory -Force -Path $publishDir | Out-Null

$hostProj = Resolve-Proj 'dotnet\BobEar.Host\BobEar.Host.csproj'
$plugins = @(
    'dotnet\commands\seats\BobEar.Command.Seats.csproj',
    'dotnet\commands\help\BobEar.Command.Help.csproj',
    'dotnet\seats\cursor\BobEar.Seat.Cursor.csproj',
    'dotnet\seats\copilot\BobEar.Seat.Copilot.csproj'
)

Write-Host ("INFO Build-BobEarNet Version={0} Runtime={1}" -f $Version, $Runtime)

function Invoke-Dotnet([string[]]$argv) {
    $prevEap = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    & $Dotnet @argv
    $code = $LASTEXITCODE
    $ErrorActionPreference = $prevEap
    if ($code -ne 0) { throw "dotnet failed exit $code" }
}

Invoke-Dotnet @(
    'publish', $hostProj,
    '-c', $Configuration,
    '-r', $Runtime,
    '--self-contained', 'true',
    '-o', $publishDir,
    '-p:PublishSingleFile=false',
    "-p:Version=$Version",
    '-p:IncludeSourceRevisionInInformationalVersion=false'
)

foreach ($rel in $plugins) {
    $proj = Resolve-Proj $rel
    Invoke-Dotnet @(
        'publish', $proj,
        '-c', $Configuration,
        '-o', $publishDir,
        '--no-self-contained',
        "-p:Version=$Version",
        '-p:IncludeSourceRevisionInInformationalVersion=false'
    )
}

$exe = Join-Path $publishDir 'bob-ear.exe'
if (-not (Test-Path -LiteralPath $exe)) { throw "missing published exe: $exe" }
foreach ($dll in @(
        'BobEar.Command.Seats.dll',
        'BobEar.Command.Help.dll',
        'BobEar.Seat.Cursor.dll',
        'BobEar.Seat.Copilot.dll',
        'BobEar.Contracts.dll'
    )) {
    if (-not (Test-Path -LiteralPath (Join-Path $publishDir $dll))) { throw "missing $dll" }
}

Write-Host ("OK bob-ear.exe -> {0}" -f $exe)
Write-Output $exe
