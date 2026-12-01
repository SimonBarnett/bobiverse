#Requires -Version 5.1
<#
.SYNOPSIS
  Compile scripts\jeeves_main.py into jeeves.exe (PyInstaller, one file). FR #2301 / WP3 of #1993.
.DESCRIPTION
  Called by Pack-BobiverseRelease.ps1 for the Jeeves MSI. Target box needs neither Python nor PyInstaller.
  Smoke: jeeves.exe --self-test --check imports (exit 0/1/2 contract).
.OUTPUTS
  Full path of the built jeeves.exe.
#>
[CmdletBinding()]
param(
    [string]$RepoRoot = '',
    [Parameter(Mandatory = $true)][string]$OutDir,
    [string]$Python = '',
    [switch]$SkipSmoke,
    # FR #6395: SHA embedded into jeeves_build_meta so jeeves.exe --version prints it.
    [string]$SourceCommit = ''
)
$ErrorActionPreference = 'Stop'
$cm = Join-Path $PSScriptRoot 'Bobiverse-Common.ps1'
if (-not (Test-Path -LiteralPath $cm)) {
    $cm = Join-Path (Split-Path -Parent (Split-Path -Parent $PSScriptRoot)) 'common\scripts\Bobiverse-Common.ps1'
}
. $cm
if (-not $RepoRoot) { $RepoRoot = Get-BobiverseRepoRoot -ScriptDir $PSScriptRoot }
$src = Get-BobiverseRepoPath -Root $RepoRoot -Rel 'scripts\jeeves_main.py'
if (-not (Test-Path -LiteralPath $src)) { throw "missing $src" }

$pyPaths = @(Get-BobiverseRepoDirs -Root $RepoRoot -Sub 'scripts')
$pathArgs = @(); foreach ($pp in $pyPaths) { $pathArgs += @('--paths', $pp) }

# Monitor checks are imported as libraries by --self-test/--heal (WP2).
$monDir = Get-BobiverseRepoPath -Root $RepoRoot -Rel 'jeeves\tools\monitor'
if ($monDir -and (Test-Path -LiteralPath $monDir)) {
    $pathArgs += @('--paths', $monDir)
}

$hidden = @(
    'irc_agent', 'bobcallback', 'gitclaim', 'bobreport', 'intake', 'jeeves_locks', 'jeeves_maintenance', 'jeeves_checks', 'focus_ignore',
    'chair_commands', 'chair_health', 'chair_oper',
    'shop_chanserv', 'shop_listen', 'shop_ops',
    'health', 'queue_flow', 'focus_seat', 'webhook_health',
    # FR #6391: ticket-closure live source + Bob wake webhook (monitor package).
    'ticket_closure', 'wake_brief', 'wake_grok_bot_bob',
    # FR #6436 / #6440 / #6441 / #6442: settings + HTTP + auth + migrate/apply.
    'jeeves_settings', 'jeeves_settings_http', 'jeeves_settings_auth',
    # FR #6439: stall HTTPS callbacks (reuse wake URL) + detectors/filer used by chair_health.
    'stall_callbacks', 'stall_detectors', 'stall_filer',
    # FR #6487: !build recipe parse needs PyYAML inside the frozen exe.
    'yaml', '_yaml', 'bobiverse_build',
    # FR #8770: chair_commands imports builds_catalog for BUILD_USAGE_LINES.
    # BOB-01/03 / FR #8707 / #8710: models Weights GET + validate combo catalogue.
    # FR #9224 / #8820: POST /bob/v1/models/refresh must ship inside frozen jeeves.exe.
    'models_catalog', 'models_refresh', 'builds_catalog',
    # FR #10080: /mcp imports these inside handle_request. Freeze them explicitly.
    'bob_mcp', 'bob_skill_catalog',
    # gitjobs MSSQL: pyodbc is imported inside open_store, so the freeze must name it.
    'pyodbc', 'gitjobs_conn', 'gitjobs_store', 'gitjobs_http'
)
$hiddenArgs = @(); foreach ($h in $hidden) { $hiddenArgs += @('--hidden-import', $h) }
# FR #6487: pull PyYAML package data/extensions into the freeze when installed on the build host.
$hiddenArgs += @('--collect-all', 'yaml')
# pyodbc ships a .pyd. --hidden-import alone can miss it.
$hiddenArgs += @('--collect-all', 'pyodbc')

# FR #2522: bundle jeeves\checks (check_*.py plugins loaded by --self-test). Changes ship via PR + MRB + rebuild.
$checksDir = Get-BobiverseRepoPath -Root $RepoRoot -Rel 'jeeves\checks'
if ($checksDir -and (Test-Path -LiteralPath $checksDir)) {
    $hiddenArgs += @('--add-data', ('{0};checks' -f $checksDir))
}

if (-not $Python) {
    foreach ($c in @((Get-Command python.exe -ErrorAction SilentlyContinue).Source, 'C:\Program Files\Python312\python.exe', 'C:\Python312\python.exe')) {
        if ($c -and (Test-Path -LiteralPath $c)) { $Python = $c; break }
    }
}
if (-not $Python) { throw 'python.exe not found (needed to build jeeves.exe)' }
$prevEap = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
& $Python -m PyInstaller --version *> $null
$pyiOk = ($LASTEXITCODE -eq 0)
$ErrorActionPreference = $prevEap
if (-not $pyiOk) { throw "PyInstaller missing for $Python (pip install pyinstaller)" }

# FR #6553: fail early when PyYAML is absent --- --collect-all yaml cannot embed what is not installed.
& $Python -c "import yaml" 2>$null
if ($LASTEXITCODE -ne 0) {
    throw "FR #6487/#6553: PyYAML required on freeze host (pip install -r common/requirements-freeze.txt or Install-BobiversePythonDeps)"
}
& $Python -c "import pyodbc" 2>$null
if ($LASTEXITCODE -ne 0) {
    throw "pyodbc required on freeze host so jeeves.exe can open gitjobs (pip install -r common/requirements-freeze.txt)"
}

$work = Join-Path $OutDir 'jeeves-build'
if (Test-Path -LiteralPath $work) { Remove-Item -LiteralPath $work -Recurse -Force }
New-Item -ItemType Directory -Force -Path $work | Out-Null
$dist = Join-Path $work 'dist'
# FR #6395: resolve SourceCommit (explicit > WORKFLOW_COMMIT > git HEAD > unknown)
if (-not $SourceCommit) { $SourceCommit = [string]$env:WORKFLOW_COMMIT }
if (-not $SourceCommit) {
    $prevEapGit = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    $gitOut = & git -C $RepoRoot rev-parse HEAD 2>$null
    $gitCode = $LASTEXITCODE
    $ErrorActionPreference = $prevEapGit
    if ($gitCode -eq 0 -and $gitOut) { $SourceCommit = ([string]$gitOut).Trim() } else { $SourceCommit = '' }
}
if (-not $SourceCommit) { $SourceCommit = 'unknown' }
$SourceCommit = ($SourceCommit -replace '[^0-9a-fA-F]', '').ToLowerInvariant()
if (-not $SourceCommit) { $SourceCommit = 'unknown' }
# Co-located stub next to jeeves_main.py wins PyInstaller analysis over --paths.
# Overwrite that stub for the freeze, then restore (same pattern as Build-BobWorker / MRB #6352).
$metaLines = @(
    '# Generated by Build-Jeeves.ps1 (FR #6395); do not edit.'
    ('SOURCE_COMMIT = "{0}"' -f $SourceCommit)
)
$stubMeta = Get-BobiverseRepoPath -Root $RepoRoot -Rel 'scripts\jeeves_build_meta.py'
$stubBackup = Join-Path $work 'jeeves_build_meta.py.stub-bak'
$restoredStub = $false
if (-not (Test-Path -LiteralPath $stubMeta)) { throw "missing stub $stubMeta" }
Copy-Item -LiteralPath $stubMeta -Destination $stubBackup -Force
$metaLines | Set-Content -Encoding ascii -LiteralPath $stubMeta
Write-Host ("INFO SourceCommit={0} (stub overwritten for freeze)" -f $SourceCommit)

$argList = @('-m', 'PyInstaller', '--noconfirm', '--clean', '--onefile', '--console', '--name', 'jeeves',
    '--distpath', $dist, '--workpath', (Join-Path $work 'build'), '--specpath', $work)
$argList += $pathArgs
$argList += $hiddenArgs
# FR #2728: bundle VERSION into _MEIPASS as last-resort when install-root resolve fails.
$verCandidates = @(
    (Join-Path $RepoRoot 'VERSION'),
    (Get-BobiverseRepoPath -Root $RepoRoot -Rel 'VERSION'),
    (Join-Path $RepoRoot 'common\VERSION')
)
$verFile = $verCandidates | Where-Object { $_ -and (Test-Path -LiteralPath $_) } | Select-Object -First 1
if ($verFile) {
    $argList += @('--add-data', ($verFile + ';.'))
}
# BOB-04 / FR #8709: bundle valid-combos seed into _MEIPASS/defaults for receiver start-up.
$seedFile = Get-BobiverseRepoPath -Root $RepoRoot -Rel 'common\defaults\models-valid-combos.seed.json'
if (-not $seedFile -or -not (Test-Path -LiteralPath $seedFile)) {
    throw 'Build-Jeeves requires common\defaults\models-valid-combos.seed.json (FR #8709)'
}
$argList += @('--add-data', ($seedFile + ';defaults'))
$argList += @('--exclude-module', 'tkinter', '--exclude-module', 'numpy', '--exclude-module', 'pandas', '--exclude-module', 'matplotlib', $src)

$argText = (($argList | ForEach-Object {
        $v = [string]$_
        if ($v -match '[\s"]') { '"' + $v.Replace('"', '\"') + '"' } else { $v }
    }) -join ' ')
$logPath = Join-Path $work 'pyinstaller.stdout.log'
$errPath = Join-Path $work 'pyinstaller.stderr.log'
try {
    $proc = Start-Process -FilePath $Python -ArgumentList $argText -WorkingDirectory $RepoRoot -Wait -PassThru -NoNewWindow `
        -RedirectStandardOutput $logPath -RedirectStandardError $errPath
    $code = $proc.ExitCode
    $log = @()
    if (Test-Path -LiteralPath $logPath) { $log += Get-Content -LiteralPath $logPath }
    if (Test-Path -LiteralPath $errPath) { $log += Get-Content -LiteralPath $errPath }
    $exe = Join-Path $dist 'jeeves.exe'
    if ($code -ne 0 -or -not (Test-Path -LiteralPath $exe)) {
        ($log | Select-Object -Last 25) | ForEach-Object { Write-Host "  pyinstaller: $_" }
        throw "PyInstaller failed (exit $code)"
    }
} finally {
    if ((Test-Path -LiteralPath $stubBackup) -and (Test-Path -LiteralPath $stubMeta)) {
        Copy-Item -LiteralPath $stubBackup -Destination $stubMeta -Force
        Remove-Item -LiteralPath $stubBackup -Force -ErrorAction SilentlyContinue
        $restoredStub = $true
        Write-Host 'INFO restored jeeves_build_meta.py stub after freeze'
    }
}
if (-not $restoredStub) { Write-Host 'WARN FR #6395 stub restore skipped' }
# FR #6395: frozen --version must print the embedded SourceCommit (when not unknown).
if ($SourceCommit -and $SourceCommit -ne 'unknown') {
    $prevEapVer = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    $verOut = & $exe --version 2>&1
    $verCode = $LASTEXITCODE
    $ErrorActionPreference = $prevEapVer
    $verText = (($verOut | Out-String) -replace '\s', '').Trim()
    if ($verCode -ne 0 -or $verText.ToLowerInvariant() -ne $SourceCommit.ToLowerInvariant()) {
        throw ("jeeves.exe --version='{0}' expected '{1}' (exit {2})" -f $verText, $SourceCommit, $verCode)
    }
    Write-Host ("INFO jeeves.exe --version={0}" -f $verText)
}

# FR #4608: frozen embed must carry MRB exact-seat gitclaim (FR #2604 / #4606).
$assertEmbed = Get-BobiverseRepoPath -Root $RepoRoot -Rel 'common\scripts\assert_jeeves_gitclaim_embed.py'
if (-not $assertEmbed -or -not (Test-Path -LiteralPath $assertEmbed)) {
    $assertEmbed = Join-Path $RepoRoot 'common\scripts\assert_jeeves_gitclaim_embed.py'
}
if (-not (Test-Path -LiteralPath $assertEmbed)) {
    $assertEmbed = Join-Path (Split-Path -Parent (Split-Path -Parent $PSScriptRoot)) 'common\scripts\assert_jeeves_gitclaim_embed.py'
}
if (Test-Path -LiteralPath $assertEmbed) {
    $prevEap = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    & $Python $assertEmbed $work
    $acode = $LASTEXITCODE
    $ErrorActionPreference = $prevEap
    if ($acode -ne 0) {
        throw "FR #4608 assert_jeeves_gitclaim_embed failed (exit $acode)"
    }
} else {
    Write-Host 'WARN FR #4608: assert_jeeves_gitclaim_embed.py missing; skip embed pin'
}

# FR #6558 / #6576: frozen embed must carry build-route claim expiry/logging (fail closed).
$assertClaim = Get-BobiverseRepoPath -Root $RepoRoot -Rel 'common\scripts\assert_build_claim_embed.py'
if (-not $assertClaim -or -not (Test-Path -LiteralPath $assertClaim)) {
    $assertClaim = Join-Path $RepoRoot 'common\scripts\assert_build_claim_embed.py'
}
if (-not (Test-Path -LiteralPath $assertClaim)) {
    $assertClaim = Join-Path (Split-Path -Parent (Split-Path -Parent $PSScriptRoot)) 'common\scripts\assert_build_claim_embed.py'
}
if (-not (Test-Path -LiteralPath $assertClaim)) {
    throw 'FR #6558 assert_build_claim_embed.py missing (fail closed)'
}
$prevEap = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
& $Python $assertClaim $work
$acode = $LASTEXITCODE
$ErrorActionPreference = $prevEap
if ($acode -ne 0) {
    throw "FR #6558 assert_build_claim_embed failed (exit $acode)"
}

if (-not $SkipSmoke) {
    $prevEap = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    $probeHome = Join-Path $work 'smoke-home'
    New-Item -ItemType Directory -Force -Path $probeHome | Out-Null
    $probe = & $exe --self-test --check imports --home $probeHome --json 2>&1
    $pcode = $LASTEXITCODE
    $ErrorActionPreference = $prevEap
    if ($pcode -notin 0, 1) {
        throw "jeeves.exe smoke --self-test failed (exit $pcode): $($probe | Out-String)"
    }
    Write-Host ("INFO jeeves.exe smoke --self-test exit={0}" -f $pcode)
}

# FR #6487: frozen embed must carry PyYAML so !build can parse .bobiverse/build.yml.
$assertYaml = Get-BobiverseRepoPath -Root $RepoRoot -Rel 'common\scripts\assert_jeeves_yaml_embed.py'
if (-not $assertYaml -or -not (Test-Path -LiteralPath $assertYaml)) {
    $assertYaml = Join-Path $RepoRoot 'common\scripts\assert_jeeves_yaml_embed.py'
}
if (Test-Path -LiteralPath $assertYaml) {
    $prevEap = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    & $Python $assertYaml $work
    $acode = $LASTEXITCODE
    $ErrorActionPreference = $prevEap
    if ($acode -ne 0) {
        throw "FR #6487 assert_jeeves_yaml_embed failed (exit $acode)"
    }
} else {
    Write-Host 'WARN FR #6487: assert_jeeves_yaml_embed.py missing; skip yaml embed pin'
}

$assertPyodbc = Get-BobiverseRepoPath -Root $RepoRoot -Rel 'common\scripts\assert_jeeves_pyodbc_embed.py'
if (-not $assertPyodbc -or -not (Test-Path -LiteralPath $assertPyodbc)) {
    $assertPyodbc = Join-Path $RepoRoot 'common\scripts\assert_jeeves_pyodbc_embed.py'
}
if (-not (Test-Path -LiteralPath $assertPyodbc)) {
    throw 'assert_jeeves_pyodbc_embed.py missing (fail closed)'
}
$prevEap = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
$null = & $Python $assertPyodbc $work
$acode = $LASTEXITCODE
$ErrorActionPreference = $prevEap
if ($acode -ne 0) {
    throw "assert_jeeves_pyodbc_embed failed (exit $acode)"
}

# FR #6487: build-host parse of the repo recipe (frozen import covered by embed assert).
$recipeFile = Join-Path $RepoRoot '.bobiverse\build.yml'
if (-not (Test-Path -LiteralPath $recipeFile)) {
    $recipeFile = Get-BobiverseRepoPath -Root $RepoRoot -Rel '.bobiverse\build.yml'
}
if ($recipeFile -and (Test-Path -LiteralPath $recipeFile)) {
    $prevEap = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    & $Python -c "import sys; from pathlib import Path; sys.path.insert(0, r'$RepoRoot\common\scripts'); import bobiverse_build as bb; r=bb.load_recipe(Path(r'$RepoRoot')); print('FR #6487 recipe machine=' + r.machine)"
    $rcode = $LASTEXITCODE
    $ErrorActionPreference = $prevEap
    if ($rcode -ne 0) {
        throw "FR #6487 recipe parse smoke failed (exit $rcode)"
    }
}

Write-Host ("INFO built {0} ({1:N1} MB)" -f $exe, ((Get-Item -LiteralPath $exe).Length / 1MB))
$exe
