#Requires -Version 5.1
<#
.SYNOPSIS
  FR #10550: install tip bob-ear, bob-worker, and bob-tray from green CI artifacts (flamingo).

.DESCRIPTION
  Operator tool for machine=flamingo (and other fleet bob installs). Resolves or
  downloads successful build-bob-ear.yml / build-bob-worker.yml / build-bob-tray.yml
  artifacts on main, then either prints a DryRun JSON plan (default) or -Install
  applies via Install-BobEarExe, Install-BobWorkerHotpatch, Install-BobTrayHotpatch.

  Live order: worker, tray (no ircBob restart), ear, Restart-Service ircBob only,
  Ensure-FlamingoSeatsOff, Write-BobTrayDeployedIdentity from ear provenance.

  CAST IRON:
  - Default is DryRun when -Install is absent.
  - Never touches Ergo, BobIrcd, ircd.yaml, NickServ, CredMan, identity, queue.json.
  - Never installs from failed/red workflow runs or hash mismatch.
  - Do not auto-restart the tray with ircBob; tray restart is operator-owned (#10559).

.PARAMETER Install
  Apply hotpatch on this box. Required to mutate live files.

.PARAMETER EarArtifactDir
  Pre-staged bob-ear CI artifact folder (bob-ear.exe + provenance.txt).

.PARAMETER WorkerArtifactDir
  Pre-staged bob-worker CI artifact folder.

.PARAMETER TrayArtifactDir
  Pre-staged bob-tray CI artifact folder (tools\Watch-BobTray.ps1 present).
#>
[CmdletBinding()]
param(
    [switch]$Install,
    [switch]$DryRun,
    [string]$InstallRoot = '',
    [string]$EarArtifactDir = '',
    [string]$WorkerArtifactDir = '',
    [string]$TrayArtifactDir = '',
    [string]$EarWorkflowRunId = '',
    [string]$WorkerWorkflowRunId = '',
    [string]$TrayWorkflowRunId = '',
    [string]$Repo = 'SimonBarnett/bobiverse',
    [switch]$SkipEarServiceRestart,
    [switch]$SkipEnsureSeatsOff,
    [switch]$SkipSmokeEar
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$commonRel = Join-Path $PSScriptRoot '..\..\..\common\scripts\Bobiverse-Common.ps1'
if (Test-Path -LiteralPath $commonRel) { . $commonRel }

function Write-FlamingoTipJson {
    param([hashtable]$Obj)
    Write-Output ($Obj | ConvertTo-Json -Compress -Depth 12)
}

function Resolve-FlamingoTipInstallRoot {
    param([string]$Requested)
    if ($Requested -and $Requested.Trim()) {
        return [IO.Path]::GetFullPath($Requested.Trim().TrimEnd('\', '/'))
    }
    foreach ($cand in @($env:BOB_INSTALL_ROOT, 'C:\AI\bob', 'C:\ai\bob', 'D:\ai\bob')) {
        if (-not $cand) { continue }
        $p = [IO.Path]::GetFullPath([string]$cand)
        if (Test-Path -LiteralPath (Join-Path $p 'scripts\Start-Bob.ps1')) { return $p }
    }
    return [IO.Path]::GetFullPath('C:\AI\bob')
}

function Get-FlamingoTipSha256 {
    param([string]$Path)
    return (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
}

function Get-FlamingoTipProvValue {
    param([string]$Path, [string]$Key)
    if (-not (Test-Path -LiteralPath $Path)) { return '' }
    foreach ($line in Get-Content -LiteralPath $Path -ErrorAction SilentlyContinue) {
        $t = [string]$line
        if ($t -match ('^\s*' + [regex]::Escape($Key) + '\s*=\s*(.+)\s*$')) {
            return $Matches[1].Trim()
        }
    }
    return ''
}

function Resolve-FlamingoTipArtifactDir {
    param(
        [string]$Requested,
        [string]$RunId,
        [string]$WorkflowName,
        [string]$ArtName,
        [string]$ExeName,
        [string]$RepoName
    )
    if ($Requested -and $Requested.Trim()) {
        $p = [IO.Path]::GetFullPath($Requested.Trim())
        if (Test-Path -LiteralPath (Join-Path $p "tools\Watch-BobTray.ps1")) {
            return @{ path = $p; run_id = $null; source = 'artifact_dir' }
        }
        $exe = Get-ChildItem -LiteralPath $p -Recurse -Filter $ExeName -File -ErrorAction SilentlyContinue |
            Select-Object -First 1
        if (-not $exe) { throw "ArtifactDir missing $ExeName under $p" }
        $dir = $exe.Directory.FullName
        if (($exe.Name -eq 'bob-tray.exe') -and (Test-Path -LiteralPath (Join-Path $dir 'Watch-BobTray.ps1'))) {
            $dir = $exe.Directory.Parent.FullName
        }
        return @{ path = $dir; run_id = $null; source = 'artifact_dir' }
    }
    $gh = Get-Command gh -ErrorAction SilentlyContinue
    if (-not $gh) { throw "gh missing; pass -EarArtifactDir / -WorkerArtifactDir / -TrayArtifactDir" }
    $rid = [string]$RunId
    if (-not $rid) {
        $runJson = & gh run list -R $RepoName --workflow $WorkflowName --branch main --status success --limit 1 --json databaseId,headSha 2>$null
        $runs = @($runJson | ConvertFrom-Json)
        if ($runs.Count -lt 1 -or -not $runs[0].databaseId) {
            throw "no successful $WorkflowName on main; FR build failures; do not -Install"
        }
        $rid = [string]$runs[0].databaseId
    }
    else {
        $one = & gh run view $rid -R $RepoName --json conclusion,status 2>$null | ConvertFrom-Json
        if (-not $one) { throw "gh run view failed for $rid" }
        if ([string]$one.status -ne 'completed' -or [string]$one.conclusion -ne 'success') {
            throw "run $rid not success"
        }
    }
    $tmp = Join-Path $env:TEMP ('bob-tip10550-' + [guid]::NewGuid().ToString('n').Substring(0, 8))
    New-Item -ItemType Directory -Force -Path $tmp | Out-Null
    & gh run download $rid -R $RepoName -n $ArtName -D $tmp 2>$null | Out-Null
    $exe = Get-ChildItem -LiteralPath $tmp -Recurse -Filter $ExeName -File -ErrorAction SilentlyContinue |
        Select-Object -First 1
    if (-not $exe) { throw "gh download $rid missing $ExeName" }
    return @{ path = $exe.Directory.FullName; run_id = $rid; source = 'gh_run_download' }
}

function Assert-FlamingoTipEarArtifact {
    param([string]$Dir)
    $exe = Join-Path $Dir 'bob-ear.exe'
    if (-not (Test-Path -LiteralPath $exe)) {
        $found = Get-ChildItem -LiteralPath $Dir -Recurse -Filter 'bob-ear.exe' -File | Select-Object -First 1
        if (-not $found) { throw "missing bob-ear.exe under $Dir" }
        $exe = $found.FullName
        $Dir = $found.Directory.FullName
    }
    $sha = Get-FlamingoTipSha256 -Path $exe
    $prov = Join-Path $Dir 'provenance.txt'
    return @{ dir = $Dir; exe = $exe; sha256 = $sha; source_commit = (Get-FlamingoTipProvValue -Path $prov -Key 'source_commit') }
}

function Assert-FlamingoTipWorkerArtifact {
    param([string]$Dir)
    $exe = Join-Path $Dir 'bob-worker.exe'
    if (-not (Test-Path -LiteralPath $exe)) { throw "missing bob-worker.exe under $Dir" }
    return @{ dir = $Dir; sha256 = (Get-FlamingoTipSha256 -Path $exe) }
}

function Assert-FlamingoTipTrayArtifact {
    param([string]$Dir)
    if (-not (Test-Path -LiteralPath (Join-Path $Dir 'tools\Watch-BobTray.ps1'))) {
        $inner = Get-ChildItem -LiteralPath $Dir -Directory -ErrorAction SilentlyContinue |
            Where-Object { Test-Path -LiteralPath (Join-Path $_.FullName 'tools\Watch-BobTray.ps1') } |
            Select-Object -First 1
        if ($inner) { $Dir = $inner.FullName }
        else { throw "tray artifact missing tools\Watch-BobTray.ps1 under $Dir" }
    }
    $exe = Join-Path $Dir 'tools\bob-tray.exe'
    if (-not (Test-Path -LiteralPath $exe)) { $exe = Join-Path $Dir 'bob-tray.exe' }
    if (-not (Test-Path -LiteralPath $exe)) { throw "missing bob-tray.exe under $Dir" }
    return @{ dir = $Dir; sha256 = (Get-FlamingoTipSha256 -Path $exe) }
}

# --- main ---
$live = [bool]$Install
if (-not $live) { $DryRun = $true }
if ($live -and $DryRun) {
    Write-FlamingoTipJson @{ ok = $false; error = 'refuse_both_Install_and_DryRun'; fr = 10550 }
    exit 2
}

$root = Resolve-FlamingoTipInstallRoot -Requested $InstallRoot
$scripts = $PSScriptRoot
$bobScripts = Split-Path $scripts -Parent

try {
    $earR = Resolve-FlamingoTipArtifactDir -Requested $EarArtifactDir -RunId $EarWorkflowRunId `
        -WorkflowName 'build-bob-ear.yml' -ArtName 'bob-ear' -ExeName 'bob-ear.exe' -RepoName $Repo
    $workerR = Resolve-FlamingoTipArtifactDir -Requested $WorkerArtifactDir -RunId $WorkerWorkflowRunId `
        -WorkflowName 'build-bob-worker.yml' -ArtName 'bob-worker' -ExeName 'bob-worker.exe' -RepoName $Repo
    $trayR = Resolve-FlamingoTipArtifactDir -Requested $TrayArtifactDir -RunId $TrayWorkflowRunId `
        -WorkflowName 'build-bob-tray.yml' -ArtName 'bob-tray' -ExeName 'bob-tray.exe' -RepoName $Repo
    $ear = Assert-FlamingoTipEarArtifact -Dir $earR.path
    $worker = Assert-FlamingoTipWorkerArtifact -Dir $workerR.path
    $tray = Assert-FlamingoTipTrayArtifact -Dir $trayR.path
}
catch {
    Write-FlamingoTipJson @{
        ok      = $false
        fr      = 10550
        error   = 'resolve_or_assert_failed'
        message = [string]$_.Exception.Message
        dry_run = [bool]$DryRun
        install = [bool]$Install
    }
    exit 1
}

$plan = [ordered]@{
    ok               = $true
    fr               = 10550
    action           = $(if ($live) { 'live_tip_catchup' } else { 'dry_run' })
    install_root     = $root
    dry_run          = [bool]$DryRun
    install          = [bool]$Install
    ear              = @{ artifact_dir = $ear.dir; sha256 = $ear.sha256; source_commit = $ear.source_commit; run_id = $earR.run_id }
    worker           = @{ artifact_dir = $worker.dir; sha256 = $worker.sha256; run_id = $workerR.run_id }
    tray             = @{ artifact_dir = $tray.dir; sha256 = $tray.sha256; run_id = $trayR.run_id }
    order            = @('worker', 'tray', 'ear', 'ircBob_restart', 'Ensure-FlamingoSeatsOff', 'MANIFEST')
    never            = @('Ergo', 'BobIrcd', 'ircd.yaml', 'queue.json', 'CredMan', 'identity.json')
    restart_ircbob   = -not $SkipEarServiceRestart
}

if (-not $live) {
    Write-FlamingoTipJson $plan
    exit 0
}

$pausePath = Join-Path $root 'config\ear-pin.upgrade-pause'
$pauseTouched = $false
try {
    if (Test-Path -LiteralPath (Join-Path $root 'config\ear-pin.marker')) {
        $configDir = Join-Path $root 'config'
        if (-not (Test-Path -LiteralPath $configDir)) {
            New-Item -ItemType Directory -Force -Path $configDir | Out-Null
        }
        if (-not (Test-Path -LiteralPath $pausePath)) {
            [IO.File]::WriteAllText($pausePath, ("fr=10550 utc={0}`n" -f ([datetime]::UtcNow.ToString('o'))), (New-Object Text.UTF8Encoding $false))
            $pauseTouched = $true
        }
    }

    $workerScript = Join-Path $bobScripts 'Install-BobWorkerHotpatch.ps1'
    $trayScript = Join-Path $bobScripts 'Install-BobTrayHotpatch.ps1'
    $earScript = Join-Path $bobScripts 'Install-BobEarExe.ps1'
    foreach ($req in @($workerScript, $trayScript, $earScript)) {
        if (-not (Test-Path -LiteralPath $req)) { throw "missing $req" }
    }

    $useBypass = [bool](Get-Command Invoke-BobiverseBypassFileScript -ErrorAction SilentlyContinue)
    if ($useBypass) {
        $wEc = Invoke-BobiverseBypassFileScript -FilePath $workerScript -ArgumentList @(
            '-InstallRoot', $root, '-ArtifactDir', $worker.dir
        )
        if ($wEc -ne 0) { throw "worker hotpatch exit $wEc" }
        $tEc = Invoke-BobiverseBypassFileScript -FilePath $trayScript -ArgumentList @(
            '-InstallRoot', $root, '-ArtifactDir', $tray.dir
        )
        if ($tEc -ne 0) { throw "tray hotpatch exit $tEc" }
    }
    else {
        & $workerScript -InstallRoot $root -ArtifactDir $worker.dir
        if ($LASTEXITCODE -ne 0 -and $null -ne $LASTEXITCODE) { throw "worker hotpatch exit $LASTEXITCODE" }

        & $trayScript -InstallRoot $root -ArtifactDir $tray.dir
        if ($LASTEXITCODE -ne 0 -and $null -ne $LASTEXITCODE) { throw "tray hotpatch exit $LASTEXITCODE" }
    }

    $provPath = Join-Path $ear.dir 'provenance.txt'
    $earArgList = @('-InstallRoot', $root, '-SourceExe', $ear.exe)
    if (Test-Path -LiteralPath $provPath) { $earArgList += @('-ProvenancePath', $provPath) }
    if ($SkipSmokeEar) { $earArgList += '-SkipSmoke' }
    if ($useBypass) {
        $eEc = Invoke-BobiverseBypassFileScript -FilePath $earScript -ArgumentList $earArgList
        if ($eEc -ne 0) { throw "ear install exit $eEc" }
    }
    else {
        $earArgs = @{ InstallRoot = $root; SourceExe = $ear.exe }
        if (Test-Path -LiteralPath $provPath) { $earArgs['ProvenancePath'] = $provPath }
        if ($SkipSmokeEar) { $earArgs['SkipSmoke'] = $true }
        & $earScript @earArgs
        if ($LASTEXITCODE -ne 0 -and $null -ne $LASTEXITCODE) { throw "ear install exit $LASTEXITCODE" }
    }

    if (-not $SkipEarServiceRestart) {
        $svc = Get-Service ircBob -ErrorAction SilentlyContinue
        if ($svc) {
            Restart-Service ircBob -Force
            Start-Sleep -Seconds 3
        }
        else {
            Write-Host 'WARN ircBob service not found; operator restart required'
        }
    }

    if (-not $SkipEnsureSeatsOff) {
        $ensure = Join-Path $scripts 'Ensure-FlamingoSeatsOff.ps1'
        if (Test-Path -LiteralPath $ensure) {
            & $ensure -InstallRoot $root
        }
    }

    $commit = $ear.source_commit
    if (-not $commit) {
        $commit = (Get-FlamingoTipProvValue -Path (Join-Path $root 'scripts\provenance.txt') -Key 'source_commit')
    }
    if ($commit -and $commit -match '^[0-9a-fA-F]{7,40}$') {
        $ident = Join-Path $bobScripts 'Write-BobTrayDeployedIdentity.ps1'
        if (Test-Path -LiteralPath $ident) {
            & $ident -InstallRoot $root -Commit $commit -Fr '10550' -Builder 'Install-FlamingoBobTipCatchUp.ps1'
        }
    }

    $plan.action = 'live_tip_catchup_done'
    $plan.ear_pin_pause = $pauseTouched
    Write-FlamingoTipJson $plan
    exit 0
}
catch {
    Write-FlamingoTipJson @{
        ok      = $false
        fr      = 10550
        error   = 'live_failed'
        message = [string]$_.Exception.Message
        install = $true
        dry_run = $false
    }
    exit 2
}