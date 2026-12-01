#Requires -Version 5.1
<#
.SYNOPSIS
  FR #11426: resolve the five bob MSI producer artifacts for an exact commit.

.DESCRIPTION
  Downloads bob-ear, bob-worker, bob-tray, bob-status, and bob-agentwatcher
  GitHub Actions artifacts whose workflow run headSha matches TargetCommit.
  Never falls back to an older successful run or another SHA.

.PARAMETER TargetCommit
  Full 40-hex workflow commit (WORKFLOW_COMMIT).

.PARAMETER Repo
  owner/name (default SimonBarnett/bobiverse).

.PARAMETER OutRoot
  Fresh directory; one subfolder per producer id is created.

.PARAMETER PreflightOnly
  Resolve run ids only; do not download (for missing-producer diagnostics).
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$TargetCommit,
    [string]$Repo = 'SimonBarnett/bobiverse',
    [string]$OutRoot = '',
    [switch]$PreflightOnly
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'

function Assert-FullSha {
    param([string]$Sha)
    $s = ([string]$Sha).Trim().ToLowerInvariant()
    if ($s -notmatch '^[0-9a-f]{40}$') {
        throw "FR #11426 TargetCommit must be full 40-hex SHA (got '$Sha')"
    }
    return $s
}

function Find-ProducerRun {
    param(
        [string]$RepoName,
        [string]$WorkflowFile,
        [string]$WantSha
    )
    $gh = Get-Command gh -ErrorAction SilentlyContinue
    if (-not $gh) { throw 'gh missing; cannot resolve producer artifacts' }
    $json = & gh run list -R $RepoName --workflow $WorkflowFile --json databaseId,headSha,status,conclusion,createdAt,event `
        --limit 30 2>&1
    if ($LASTEXITCODE -ne 0) {
        throw ("gh run list failed workflow={0}: {1}" -f $WorkflowFile, ($json | Out-String))
    }
    $runs = @($json | ConvertFrom-Json)
    $candidates = @($runs | Where-Object {
            ([string]$_.headSha).ToLowerInvariant() -eq $WantSha -and
            [string]$_.status -eq 'completed' -and
            [string]$_.conclusion -eq 'success'
        })
    if ($candidates.Count -lt 1) {
        throw (
            "FR #11426 no successful $WorkflowFile run for commit $WantSha; "
            + "dispatch the producer on a ref still at that SHA"
        )
    }
    $pick = $candidates | Sort-Object -Property createdAt -Descending | Select-Object -First 1
    return [string]$pick.databaseId
}

function Download-ProducerArtifact {
    param(
        [string]$RepoName,
        [string]$RunId,
        [string]$ArtifactName,
        [string]$DestDir
    )
    New-Item -ItemType Directory -Force -Path $DestDir | Out-Null
    & gh run download $RunId -R $RepoName -n $ArtifactName -D $DestDir 2>&1 | Out-Null
    if ($LASTEXITCODE -ne 0) {
        throw "gh run download failed run=$RunId artifact=$ArtifactName"
    }
}

$wantSha = Assert-FullSha $TargetCommit
if (-not $OutRoot) {
    $OutRoot = Join-Path $env:RUNNER_TEMP "bob-msi-producers-$($wantSha.Substring(0, 12))"
}
$OutRoot = [IO.Path]::GetFullPath($OutRoot)

$producers = @(
    @{ id = 'ear';     workflow = 'build-bob-ear.yml';         artifact = 'bob-ear' },
    @{ id = 'worker';  workflow = 'build-bob-worker.yml';       artifact = 'bob-worker' },
    @{ id = 'tray';    workflow = 'build-bob-tray.yml';         artifact = 'bob-tray' },
    @{ id = 'status';  workflow = 'build-bob-status.yml';       artifact = 'bob-status' },
    @{ id = 'watcher'; workflow = 'build-bob-agentwatcher.yml'; artifact = 'bob-agentwatcher' }
)

$map = [ordered]@{}
$meta = [ordered]@{ commit = $wantSha; producers = [ordered]@{} }

foreach ($p in $producers) {
    $rid = Find-ProducerRun -RepoName $Repo -WorkflowFile $p.workflow -WantSha $wantSha
    $dest = Join-Path $OutRoot $p.id
    $meta.producers[$p.id] = [ordered]@{
        workflow        = $p.workflow
        artifact        = $p.artifact
        run_id          = $rid
        artifact_dir    = $dest
    }
    if (-not $PreflightOnly) {
        if (Test-Path -LiteralPath $dest) { Remove-Item -LiteralPath $dest -Recurse -Force }
        Download-ProducerArtifact -RepoName $Repo -RunId $rid -ArtifactName $p.artifact -DestDir $dest
    }
    $map[$p.id] = $dest
}

$jsonPath = Join-Path $OutRoot 'producer-artifact-dirs.json'
$utf8 = New-Object Text.UTF8Encoding $false
[IO.File]::WriteAllText($jsonPath, (($map | ConvertTo-Json -Depth 4) + [Environment]::NewLine), $utf8)
$metaPath = Join-Path $OutRoot 'producer-artifact-meta.json'
[IO.File]::WriteAllText($metaPath, (($meta | ConvertTo-Json -Depth 6) + [Environment]::NewLine), $utf8)

Write-Output $jsonPath