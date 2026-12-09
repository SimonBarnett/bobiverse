#Requires -Version 5.1
<#
.SYNOPSIS
  Build airc-watchdog.exe (PyInstaller one-file) for FR #14171.
.OUTPUTS
  Full path of airc-watchdog.exe.
#>
[CmdletBinding()]
param(
    [string]$RepoRoot = '',
    [Parameter(Mandatory = $true)][string]$OutDir
)
$ErrorActionPreference = 'Stop'
$cm = Join-Path $PSScriptRoot 'Bobiverse-Common.ps1'
if (-not (Test-Path -LiteralPath $cm)) {
    $cm = Join-Path (Split-Path -Parent (Split-Path -Parent $PSScriptRoot)) 'common\scripts\Bobiverse-Common.ps1'
}
. $cm
if (-not $RepoRoot) { $RepoRoot = Get-BobiverseRepoRoot -ScriptDir $PSScriptRoot }
$src = Get-BobiverseRepoPath -Root $RepoRoot -Rel 'scripts\airc_watchdog_cli.py'
if (-not (Test-Path -LiteralPath $src)) { throw "missing $src" }

$py = (Get-Command python.exe -ErrorAction SilentlyContinue).Source
if (-not $py) { $py = 'C:\Program Files\Python312\python.exe' }
if (-not (Test-Path -LiteralPath $py)) { throw 'python.exe not found for airc-watchdog build' }

$pyPaths = @(Get-BobiverseRepoDirs -Root $RepoRoot -Sub 'scripts')
$pathArgs = @(); foreach ($pp in $pyPaths) { $pathArgs += @('--paths', $pp) }

$work = Join-Path $OutDir 'airc-watchdog-build'
if (Test-Path -LiteralPath $work) { Remove-Item -LiteralPath $work -Recurse -Force }
New-Item -ItemType Directory -Force -Path $work | Out-Null
$dist = Join-Path $work 'dist'
$argList = @('-m', 'PyInstaller', '--noconfirm', '--clean', '--onefile', '--console', '--name', 'airc-watchdog',
    '--distpath', $dist, '--workpath', (Join-Path $work 'build'), '--specpath', $work)
$argList += $pathArgs
$argList += @($src)
& $py @argList
if ($LASTEXITCODE -ne 0) { throw "PyInstaller airc-watchdog failed exit $LASTEXITCODE" }
$exe = Join-Path $dist 'airc-watchdog.exe'
if (-not (Test-Path -LiteralPath $exe)) { throw 'missing airc-watchdog.exe after build' }
Write-Host ("INFO Build-AircWatchdog -> {0}" -f $exe)
$exe