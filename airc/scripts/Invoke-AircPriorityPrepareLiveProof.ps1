#Requires -Version 5.1
<#
.SYNOPSIS
  FR #10028: live PRIORITY prepare form via airc relay; write redacted evidence JSON.
.DESCRIPTION
  Sends ``PRIORITY prepare form <ENAME> instance=<id>`` to ``{machine}_console`` through
  Invoke-AircRemote. Parses the ``out`` JSON line, asserts no secret-shaped substrings,
  and writes prepare-relay-result.json under -EvidenceDir. Secrets remain on the airc
  host CredMan only; never pass a password on IRC.
.NOTES
  Machine pin: marchhare (gitclaim hard pin #10028). Requires live allowlist + Node CLI on host.
#>
[CmdletBinding()]
param(
    [string]$MachineId = 'marchhare',
    [string]$InstanceId = 'hrs-dev-live1',
    [Parameter(Mandatory = $true)]
    [string]$FormName,
    [string]$Outbox = '',
    [string]$ReplyFile = '',
    [string]$EvidenceDir = '',
    [int]$TimeoutSec = 300,
    [switch]$SelfTest,
    [switch]$WhatIf
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$scriptDir = $PSScriptRoot
$remotePs1 = Join-Path $scriptDir 'Invoke-AircRemote.ps1'
if (-not (Test-Path -LiteralPath $remotePs1)) {
    throw "missing Invoke-AircRemote.ps1 at $remotePs1"
}

function New-AircPrepareCorrelationId {
    return ([guid]::NewGuid().ToString('N').Substring(0, 8))
}

function Get-AircPrepareConsoleNick {
    param([Parameter(Mandatory)][string]$MachineId)
    $mid = ($MachineId.Trim().ToLower() -replace '[^a-z0-9_-]+', '-').Trim('-_')
    if (-not $mid) { throw 'MachineId empty after sanitize' }
    return ('{0}_console' -f $mid)
}

function Protect-AircPrepareRemoteSecret {
    param([AllowNull()][string]$Text)
    if ($null -eq $Text -or $Text -eq '') { return '' }
    $s = $Text
    $s = [regex]::Replace($s, '(?i)\b(password|passwd|token|secret|sasl|nickserv|api[_-]?key)\s*[=:]\s*\S+', '$1=***')
    return $s
}

function Test-AircPrepareEvidenceSecretFree {
    param([Parameter(Mandatory)][string]$Text)
    $s = $Text
    if ($s -match '(?i)\b(password|passwd|token|secret|pwd)\s*[=:]\s*\S+') {
        throw 'evidence contains secret-shaped assignment'
    }
    if ($s -match '(?i)"(?:password|passwd|token|secret|pwd)"\s*:') {
        throw 'evidence contains secret-shaped json key'
    }
}

function Get-PreparePayloadFromOutLine {
    param([Parameter(Mandatory)][string]$Body)
    $json = $Body.Trim()
    if (-not ($json.StartsWith('{') -and $json.EndsWith('}'))) {
        throw 'out body is not a single JSON object'
    }
    return ($json | ConvertFrom-Json)
}

if ($SelfTest) {
    $sample = '{"ok":true,"runner":"cli","errors":[],"action":"prepare"}'
    Test-AircPrepareEvidenceSecretFree -Text $sample
    $bad = '{"ok":false,"password":"oops"}'
    try {
        Test-AircPrepareEvidenceSecretFree -Text $bad
        throw 'expected throw on secret key'
    } catch {
        if ($_.Exception.Message -notmatch 'secret-shaped json key') {
            throw
        }
    }
    $parsed = Get-PreparePayloadFromOutLine -Body $sample
    if (-not $parsed.ok) { throw 'sample ok missing' }
    Write-Output 'selftest-ok'
    exit 0
}

if (-not $EvidenceDir) {
    $EvidenceDir = Join-Path (Split-Path -Parent $scriptDir) 'docs\evidence\fr10028-hrsmith-tabula-prepare-relay'
}
if (-not (Test-Path -LiteralPath $EvidenceDir)) {
    New-Item -ItemType Directory -Path $EvidenceDir -Force | Out-Null
}

$corr = New-AircPrepareCorrelationId
$prepText = "PRIORITY prepare form {0} instance={1}" -f $FormName, $InstanceId
$priBody = "id={0} {1}" -f $corr, $prepText
Write-Host ("INFO machine={0} instance={1} form={2} id={3}" -f $MachineId, $InstanceId, $FormName, $corr)

if ($WhatIf) {
    $nick = Get-AircPrepareConsoleNick -MachineId $MachineId
    Write-Host ("WHATIF PRIVMSG {0} :{1}" -f $nick, (Protect-AircPrepareRemoteSecret $priBody))
    exit 0
}

if (-not $Outbox -or -not $ReplyFile) {
    throw 'live run requires -Outbox and -ReplyFile (bob ear relay)'
}

& $remotePs1 `
    -MachineId $MachineId `
    -Action Priority `
    -Text $prepText `
    -JobId $corr `
    -Outbox $Outbox `
    -ReplyFile $ReplyFile `
    -TimeoutSec $TimeoutSec
if ($LASTEXITCODE -ne 0) {
    throw "Invoke-AircRemote failed exit=$LASTEXITCODE"
}

$raw = Get-Content -LiteralPath $ReplyFile -ErrorAction Stop
$outBody = ''
$exitCode = -1
$idPat = [regex]::Escape($corr)
foreach ($line in $raw) {
    $safe = Protect-AircPrepareRemoteSecret $line
    if ($safe -match ("^out\s+id={0}\s+seq=\d+\s+(?<body>.+)$" -f $idPat)) {
        $outBody = $Matches.body
    }
    if ($safe -match ("^DONE\s+id={0}\s+exit=(?<ex>-?\d+)" -f $idPat)) {
        $exitCode = [int]$Matches.ex
    }
}
if (-not $outBody) {
    throw 'no matching out line in reply'
}
if ($exitCode -lt 0) {
    throw 'no DONE line in reply'
}
$payload = Get-PreparePayloadFromOutLine -Body $outBody
$envelope = [ordered]@{
    captured_utc = [datetime]::UtcNow.ToString('o')
    machine      = $MachineId
    instance     = $InstanceId
    form         = $FormName
    correlation  = $corr
    exit_code    = $exitCode
    payload      = $payload
}
$json = ($envelope | ConvertTo-Json -Depth 8 -Compress)
Test-AircPrepareEvidenceSecretFree -Text $json
$dest = Join-Path $EvidenceDir 'prepare-relay-result.json'
[System.IO.File]::WriteAllText($dest, $json, [System.Text.UTF8Encoding]::new($false))
Write-Host ("WROTE {0}" -f $dest)
Write-Output $dest