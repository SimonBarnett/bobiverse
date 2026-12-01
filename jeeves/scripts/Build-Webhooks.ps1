#Requires -Version 5.1
<#
.SYNOPSIS
  Freeze webhooks.exe. API and git webhooks. Does not build jeeves.exe.
#>
[CmdletBinding()]
param(
    [string]$RepoRoot = '',
    [Parameter(Mandatory)]
    [string]$OutDir,
    [string]$Python = '',
    [string]$SourceCommit = ''
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot '..\..\common\scripts\Bobiverse-Common.ps1')
. (Join-Path $PSScriptRoot '..\..\common\scripts\Bobiverse-FetchHelpers.ps1')
if (-not $RepoRoot) { $RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path }
$entry = Get-BobiverseRepoPath -Root $RepoRoot -Rel 'common\scripts\webhooks_main.py'
if (-not (Test-Path -LiteralPath $entry)) { throw "missing $entry" }
$scripts = Get-BobiverseRepoPath -Root $RepoRoot -Rel 'common\scripts'
if (-not $Python) {
    foreach ($c in @((Get-Command python.exe -ErrorAction SilentlyContinue).Source, 'C:\Program Files\Python312\python.exe')) {
        if ($c -and (Test-Path -LiteralPath $c)) { $Python = $c; break }
    }
}
if (-not $Python) { throw 'python.exe not found' }
& $Python -c "import pyodbc" 2>$null
if ($LASTEXITCODE -ne 0) { throw 'pyodbc required to freeze webhooks.exe' }
if (-not $SourceCommit) { $SourceCommit = [string]$env:WORKFLOW_COMMIT }
if (-not $SourceCommit) {
    $SourceCommit = (& git -C $RepoRoot rev-parse HEAD 2>$null)
}
$SourceCommit = ([string]$SourceCommit).Trim()
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
$work = Join-Path $OutDir 'webhooks-build'
if (Test-Path $work) { Remove-Item $work -Recurse -Force }
New-Item -ItemType Directory -Force -Path $work | Out-Null
$dist = Join-Path $work 'dist'
$hidden = @(
    'bobcallback', 'github_db_webhook', 'gitjobs_store', 'gitjobs_http', 'gitjobs_conn', 'pyodbc',
    'bobreport', 'bobhours', 'intake', 'builds_catalog', 'models_catalog', 'models_refresh',
    'jeeves_settings', 'webhook_queue'
)
# Do not splat the automatic argument variable. It drops the PyInstaller command.
$pyArgs = @(
    '-m', 'PyInstaller', '--noconfirm', '--clean', '--onefile', '--console', '--name', 'webhooks',
    '--distpath', $dist, '--workpath', (Join-Path $work 'build'), '--specpath', $work,
    '--paths', $scripts
)
foreach ($h in $hidden) { $pyArgs += @('--hidden-import', $h) }
$pyArgs += @('--collect-all', 'pyodbc')
$pyArgs += $entry
& $Python @pyArgs
if ($LASTEXITCODE -ne 0) { throw "PyInstaller webhooks.exe failed ($LASTEXITCODE)" }
$exe = Join-Path $dist 'webhooks.exe'
if (-not (Test-Path -LiteralPath $exe)) { throw 'webhooks.exe missing' }
$assertPyodbc = Get-BobiverseRepoPath -Root $RepoRoot -Rel 'common\scripts\assert_jeeves_pyodbc_embed.py'
if (-not $assertPyodbc -or -not (Test-Path -LiteralPath $assertPyodbc)) {
    $assertPyodbc = Join-Path $RepoRoot 'common\scripts\assert_jeeves_pyodbc_embed.py'
}
if (-not (Test-Path -LiteralPath $assertPyodbc)) {
    throw 'assert_jeeves_pyodbc_embed.py missing (fail closed)'
}
$prevEap = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
# FR #11543: success-stream "pyodbc present in ..." must not leak to Pack Stage-Product.
$null = & $Python $assertPyodbc $work
$acode = $LASTEXITCODE
$ErrorActionPreference = $prevEap
if ($acode -ne 0) {
    throw "assert_jeeves_pyodbc_embed failed for webhooks.exe (exit $acode)"
}
Copy-Item $exe (Join-Path $OutDir 'webhooks.exe') -Force
$hash = Get-BobiverseFileSha256 -Path (Join-Path $OutDir 'webhooks.exe')
$manifest = @{
    kit = 'webhooks'
    role = 'api-and-webhooks'
    exe = 'webhooks.exe'
    commit = $SourceCommit
    sha256 = $hash
} | ConvertTo-Json
[IO.File]::WriteAllText((Join-Path $OutDir 'MANIFEST.json'), $manifest + "`n")
Write-Host "INFO webhooks.exe sha256=$hash commit=$SourceCommit"
