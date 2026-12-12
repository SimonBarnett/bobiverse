#Requires -Version 5.1
<#
.SYNOPSIS
  FR #11426: dispatch bob MSI producer workflows still missing for TargetCommit.
.DESCRIPTION
  pull_request path filters can re-run build-bob-msi when the PR touches agentBase
  while a later commit only edits common/ and does not re-run build-bob-ear.
  Dispatch each missing producer on Ref (branch), then MSI resolve retries downloads.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$TargetCommit,
    [Parameter(Mandatory = $true)][string]$Ref,
    [string]$Repo = 'SimonBarnett/bobiverse'
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'

function Assert-FullSha {
    param([string]$Sha)
    $s = ([string]$Sha).Trim().ToLowerInvariant()
    if ($s -notmatch '^[0-9a-f]{40}$') {
        throw "TargetCommit must be full 40-hex SHA (got '$Sha')"
    }
    return $s
}

function Get-ProducerRunId {
    param(
        [string]$RepoName,
        [string]$WorkflowFile,
        [string]$WantSha
    )
    $gh = Get-Command gh -ErrorAction SilentlyContinue
    if (-not $gh) { throw 'gh missing; cannot dispatch producer workflows' }
    $json = & gh run list -R $RepoName --workflow $WorkflowFile --json databaseId,headSha,status,conclusion,createdAt `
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
    if ($candidates.Count -lt 1) { return $null }
    $pick = $candidates | Sort-Object -Property createdAt -Descending | Select-Object -First 1
    return [string]$pick.databaseId
}

$wantSha = Assert-FullSha $TargetCommit
$branch = ([string]$Ref).Trim()
if (-not $branch) { throw 'Ref (branch) required for workflow dispatch' }

$producers = @(
    'build-bob-ear.yml',
    'build-bob-worker.yml',
    'build-bob-tray.yml',
    'build-bob-status.yml',
    'build-bob-agentwatcher.yml'
)

foreach ($wf in $producers) {
    if (Get-ProducerRunId -RepoName $Repo -WorkflowFile $wf -WantSha $wantSha) {
        Write-Host "INFO FR #11426 producer ok sha=$($wantSha.Substring(0, 12)) workflow=$wf"
        continue
    }
    Write-Host "INFO FR #11426 dispatch workflow=$wf ref=$branch for commit $($wantSha.Substring(0, 12))"
    & gh workflow run $wf -R $Repo --ref $branch 2>&1 | ForEach-Object { Write-Host $_ }
    if ($LASTEXITCODE -ne 0) {
        throw "gh workflow run failed workflow=$wf ref=$branch exit=$LASTEXITCODE"
    }
}