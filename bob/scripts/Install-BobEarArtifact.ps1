#Requires -Version 5.1
<#
.SYNOPSIS
  FR #10558: install bob-ear.exe from a verified build-bob-ear CI artifact (exact commit).

.DESCRIPTION
  Default DryRun prints one JSON object. -Apply stops ircBob, calls Install-BobEarExe.ps1,
  and restarts the service. Never falls back to a local Build-BobEar freeze when gh is
  rate-limited. Pass -ArtifactDir + -Commit when offline.

.PARAMETER Apply
  Perform the install (otherwise plan only).

.PARAMETER ArtifactDir
  Pre-downloaded bob-ear artifact folder (requires -Commit).

.PARAMETER Commit
  Full 40-hex SHA; default origin/main tip from git ls-remote when omitted.

.PARAMETER InstallRoot
  Bob install root (default from BOB_INSTALL_ROOT / C:\ai\bob).
#>
[CmdletBinding()]
param(
    [switch]$Apply,
    [string]$ArtifactDir = '',
    [string]$Commit = '',
    [string]$RunId = '',
    [string]$InstallRoot = '',
    [string]$Repo = 'SimonBarnett/bobiverse',
    [string]$Workflow = 'build-bob-ear.yml',
    [string]$ArtifactName = 'bob-ear'
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$common = Join-Path $PSScriptRoot '..\..\common\scripts\Bobiverse-Common.ps1'
if (-not (Test-Path -LiteralPath $common)) {
    $common = Join-Path $PSScriptRoot 'Bobiverse-Common.ps1'
}
if (Test-Path -LiteralPath $common) { . $common }

function Write-EarArtifactJson {
    param([hashtable]$Obj)
    Write-Output ($Obj | ConvertTo-Json -Compress -Depth 12)
}

function Get-ProvMap {
    param([string]$Path)
    $map = @{}
    if (-not (Test-Path -LiteralPath $Path)) { return $map }
    Get-Content -LiteralPath $Path -ErrorAction SilentlyContinue | ForEach-Object {
        if ($_ -match '^\s*([A-Za-z0-9_]+)\s*=\s*(\S+)\s*$') {
            $map[$Matches[1]] = $Matches[2]
        }
    }
    return $map
}

function Assert-FullSha {
    param([string]$Sha)
    if ($Sha -notmatch '^[0-9a-fA-F]{40}$') {
        throw "FR #10558 commit must be full 40-hex SHA (got '$Sha')"
    }
    return $Sha.ToLowerInvariant()
}

function Test-GhRateLimitPreflight {
    $gh = Get-Command gh -ErrorAction SilentlyContinue
    if (-not $gh) { return @{ ok = $false; reason = 'gh-missing' } }
    try {
        $raw = & gh api rate_limit --jq '.resources.core.remaining,.resources.core.reset' 2>&1
        if ($LASTEXITCODE -ne 0) {
            $txt = ($raw | Out-String)
            if ($txt -match 'rate limit' -or $txt -match '403') {
                return @{ ok = $false; reason = 'rate-limited'; detail = $txt.Trim() }
            }
            return @{ ok = $false; reason = 'auth'; detail = $txt.Trim() }
        }
        $lines = @($raw)
        $rem = [int]$lines[0]
        $reset = [int]$lines[1]
        if ($rem -lt 500) {
            return @{ ok = $false; reason = 'rate-limited'; remaining = $rem; reset = $reset }
        }
        return @{ ok = $true; remaining = $rem; reset = $reset; token_source = 'gh-cli' }
    } catch {
        return @{ ok = $false; reason = 'network'; detail = $_.Exception.Message }
    }
}

function Resolve-EarArtifactDir {
    param(
        [string]$Dir,
        [string]$Rid,
        [string]$TargetSha
    )
    if ($Dir -and $Dir.Trim()) {
        $p = [IO.Path]::GetFullPath($Dir.Trim())
        if (-not (Test-Path -LiteralPath (Join-Path $p 'bob-ear.exe'))) {
            throw "ArtifactDir missing bob-ear.exe: $p"
        }
        return @{ path = $p; run_id = $Rid; source = 'artifact_dir' }
    }
    $pre = Test-GhRateLimitPreflight
    if (-not $pre.ok) {
        throw ("FR #10558 gh preflight failed reason={0} (no local-freeze fallback)" -f $pre.reason)
    }
    $gh = Get-Command gh -ErrorAction SilentlyContinue
  if (-not $gh) { throw 'gh missing; pass -ArtifactDir' }
    if ($Rid) {
        $one = & gh run view $Rid -R $Repo --json conclusion,status,headSha,workflowName 2>&1 | ConvertFrom-Json
        if (-not $one) { throw "gh run view failed for $Rid" }
        if ([string]$one.status -ne 'completed' -or [string]$one.conclusion -ne 'success') {
            throw "run $Rid not successful"
        }
        $head = Assert-FullSha ([string]$one.headSha)
        if ($head -ne $TargetSha) {
            throw "run headSha $head != target $TargetSha"
        }
    } else {
        $runs = @(& gh run list -R $Repo --workflow $Workflow --branch main --status success --json databaseId,headSha --limit 20 2>&1 | ConvertFrom-Json)
        $match = $runs | Where-Object { ([string]$_.headSha).ToLowerInvariant() -eq $TargetSha } | Select-Object -First 1
        if (-not $match) {
            throw ("no-ear-run-for-commit sha={0}; try: gh workflow run {1} --ref main" -f $TargetSha, $Workflow)
        }
        $Rid = [string]$match.databaseId
    }
    $tmp = Join-Path $env:TEMP ('bob-ear-art-' + [guid]::NewGuid().ToString('n').Substring(0, 8))
    New-Item -ItemType Directory -Force -Path $tmp | Out-Null
    & gh run download $Rid -R $Repo -n $ArtifactName -D $tmp 2>&1 | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "gh run download failed run=$Rid" }
    $exe = Get-ChildItem -LiteralPath $tmp -Recurse -Filter 'bob-ear.exe' -File | Select-Object -First 1
    if (-not $exe) { throw "download missing bob-ear.exe run=$Rid" }
    return @{ path = $exe.Directory.FullName; run_id = $Rid; source = 'gh_run_download' }
}

function Verify-EarArtifactLayout {
    param([string]$Dir, [string]$TargetSha)
    $exe = Join-Path $Dir 'bob-ear.exe'
    if (-not (Test-Path -LiteralPath $exe)) { throw "verify-failed: missing bob-ear.exe" }
    $provPath = Join-Path $Dir 'provenance.txt'
    $manPath = Join-Path $Dir 'manifest.txt'
    if (-not (Test-Path -LiteralPath $provPath)) { throw 'verify-failed: missing provenance.txt' }
    if (-not (Test-Path -LiteralPath $manPath)) { throw 'verify-failed: missing manifest.txt' }
    $provBytes = [IO.File]::ReadAllBytes($provPath)
    $manBytes = [IO.File]::ReadAllBytes($manPath)
    if ($provBytes.Length -ne $manBytes.Length) { throw 'verify-failed: manifest/provenance length mismatch' }
    for ($i = 0; $i -lt $provBytes.Length; $i++) {
        if ($provBytes[$i] -ne $manBytes[$i]) { throw 'verify-failed: manifest/provenance byte mismatch' }
    }
    $map = Get-ProvMap -Path $provPath
    foreach ($key in @('source_commit', 'workflow_commit')) {
        $val = Assert-FullSha ([string]$map[$key])
        if ($val -ne $TargetSha) {
            throw ("verify-failed: {0}={1} expected {2}" -f $key, $val, $TargetSha)
        }
    }
    $gotExe = (Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($map['exe_sha256'] -and $gotExe -ne $map['exe_sha256'].ToLowerInvariant()) {
        throw 'verify-failed: exe sha256 mismatch'
    }
    $sidecar = Join-Path $Dir 'bob-ear.exe.sha256'
    if (Test-Path -LiteralPath $sidecar) {
        $line = (Get-Content -LiteralPath $sidecar -TotalCount 1 -ErrorAction SilentlyContinue)
        if ($line -match '^([0-9a-fA-F]{64})') {
            if ($Matches[1].ToLowerInvariant() -ne $gotExe) { throw 'verify-failed: sidecar sha256 mismatch' }
        }
    }
    $companions = @(
        @{ Name = 'Start-Bob.ps1'; Key = 'start_bob_ps1_sha256' },
        @{ Name = 'Select-BobEarLaunch.ps1'; Key = 'select_bob_ear_launch_ps1_sha256' },
        @{ Name = 'Bobiverse-Common.ps1'; Key = 'bobiverse_common_ps1_sha256' },
        @{ Name = 'bobreport.py'; Key = 'runtime_bobreport_py_sha256' },
        @{ Name = 'opencode_fuel.py'; Key = 'runtime_opencode_fuel_py_sha256' }
    )
    foreach ($c in $companions) {
        $want = $map[$c.Key]
        if (-not $want) { continue }
        $p = Join-Path $Dir $c.Name
        if (-not (Test-Path -LiteralPath $p)) { throw ("verify-failed: missing companion {0}" -f $c.Name) }
        $got = (Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash.ToLowerInvariant()
        if ($got -ne $want.ToLowerInvariant()) {
            throw ("verify-failed: {0} sha256 mismatch" -f $c.Name)
        }
    }
    return @{ exe_sha256 = $gotExe; provenance = $provPath }
}

if (-not $InstallRoot) {
    foreach ($c in @($env:BOB_INSTALL_ROOT, 'C:\ai\bob', 'C:\AI\bob')) {
        if ($c -and (Test-Path -LiteralPath (Join-Path $c 'scripts\Start-Bob.ps1'))) { $InstallRoot = $c; break }
    }
}
if (-not $InstallRoot) { $InstallRoot = 'C:\ai\bob' }
$InstallRoot = [IO.Path]::GetFullPath($InstallRoot)

if ($ArtifactDir -and -not $Commit) {
    throw 'FR #10558 -ArtifactDir requires -Commit (full SHA)'
}
if (-not $Commit) {
    $git = Get-Command git -ErrorAction SilentlyContinue
    if (-not $git) { throw 'git missing; pass -Commit' }
    $remote = (& git ls-remote origin refs/heads/main 2>&1 | Select-Object -First 1)
    if ($remote -notmatch '^([0-9a-fA-F]{40})') { throw 'git ls-remote main failed' }
    $Commit = $Matches[1]
}
$targetSha = Assert-FullSha $Commit

$art = Resolve-EarArtifactDir -Dir $ArtifactDir -Rid $RunId -TargetSha $targetSha
$verify = Verify-EarArtifactLayout -Dir $art.path -TargetSha $targetSha

$plan = @{
    fr           = 10558
    commit       = $targetSha
    artifact_dir = $art.path
    artifact_src = $art.source
    run_id       = $art.run_id
    exe_sha256   = $verify.exe_sha256
    install_root = $InstallRoot
    apply        = [bool]$Apply
}

if (-not $Apply) {
    Write-EarArtifactJson -Obj ($plan + @{ status = 'dry-run' })
    exit 0
}

$installScript = Join-Path $PSScriptRoot 'Install-BobEarExe.ps1'
$prov = $verify.provenance
$depart = Join-Path $InstallRoot 'home\depart-request.txt'
New-Item -ItemType Directory -Force -Path (Split-Path $depart) | Out-Null
Set-Content -LiteralPath $depart -Value ("depart {0}" -f (Get-Date).ToUniversalTime().ToString('o')) -Encoding ASCII
Stop-Service -Name ircBob -Force -ErrorAction SilentlyContinue
$earArgs = @(
    '-InstallRoot', $InstallRoot,
    '-SourceExe', (Join-Path $art.path 'bob-ear.exe'),
    '-ProvenancePath', $prov
)
if (Get-Command Invoke-BobiverseBypassFileScript -ErrorAction SilentlyContinue) {
    $earEc = Invoke-BobiverseBypassFileScript -FilePath $installScript -ArgumentList $earArgs
    if ($earEc -ne 0) { throw "Install-BobEarExe exit $earEc (FR #12364 bypass)" }
}
else {
    & $installScript -InstallRoot $InstallRoot -SourceExe (Join-Path $art.path 'bob-ear.exe') -ProvenancePath $prov
    if ($LASTEXITCODE -ne 0 -and $null -ne $LASTEXITCODE) { throw "Install-BobEarExe exit $LASTEXITCODE" }
}
Start-Service -Name ircBob -ErrorAction Stop
$plan.status = 'applied'
Write-EarArtifactJson -Obj $plan
exit 0