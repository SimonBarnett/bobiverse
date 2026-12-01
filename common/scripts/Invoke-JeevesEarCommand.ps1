#Requires -Version 5.1
<#
.SYNOPSIS
  Send one Jeeves chair command through the local bob ear outbox and print new cmd-trace replies (FR #11306).
.DESCRIPTION
  Appends a UTF-8 PRIVMSG line via Add-BobiverseOutboxLine.ps1, resolves the ear outbox from the live
  ircBob/bob-ear --home (or BOB_HOME / BOB_EAR_OUTBOX), and prints cmd-trace rows for the command verb
  after the send baseline. Chair trace path: -Trace, JEEVES_CMD_TRACE, BOB_CHAIR_HOME, JEEVES_HOME.
.PARAMETER Command
  Chair command body, e.g. !help focus or !status.
.PARAMETER Target
  IRC target for the PRIVMSG (default #bobiverse).
.PARAMETER EarOutbox
  Override ear outbox.txt path.
.PARAMETER Trace
  Override cmd-trace.log path.
.PARAMETER TimeoutSec
  Seconds to wait for new trace rows (default 30).
.PARAMETER PollMs
  Poll interval while waiting (default 250).
.PARAMETER DryRun
  Print the PRIVMSG line only; do not write outbox or wait.
.PARAMETER SelfTest
  Parse one fixture cmd-trace row and exit.
#>
[CmdletBinding(DefaultParameterSetName = 'Run')]
param(
    [Parameter(ParameterSetName = 'Run', Mandatory = $true)]
    [string]$Command,

    [Parameter(ParameterSetName = 'Run')]
    [string]$Target = '#bobiverse',

    [Parameter(ParameterSetName = 'Run')]
    [string]$EarOutbox = '',

    [Parameter(ParameterSetName = 'Run')]
    [string]$Trace = '',

    [Parameter(ParameterSetName = 'Run')]
    [int]$TimeoutSec = 30,

    [Parameter(ParameterSetName = 'Run')]
    [int]$PollMs = 250,

    [Parameter(ParameterSetName = 'Run')]
    [switch]$DryRun,

    [Parameter(ParameterSetName = 'SelfTest')]
    [switch]$SelfTest
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

function Get-JeevesCommandVerb {
    param([Parameter(Mandatory)][string]$Text)
    $t = ($Text -replace '^\s+|\s+$', '')
    if ($t -notmatch '^!') { throw "command must start with ! (got: $Text)" }
    $rest = $t.Substring(1)
    $tok = ($rest -split '\s+', 2)[0]
    return $tok.ToLowerInvariant()
}

function Parse-JeevesCmdTraceLine {
    param([Parameter(Mandatory)][string]$Line)
    $ln = ($Line -replace "`r", '').TrimEnd()
    if (-not $ln) { return $null }
    $parts = $ln -split "`t", 4
    if ($parts.Count -lt 4) { return $null }
    return [pscustomobject]@{
        Stamp = $parts[0]
        Nick = $parts[1]
        Cmd = $parts[2].ToLowerInvariant()
        Reply = $parts[3]
    }
}

function Get-JeevesEarOutboxPath {
    param([string]$Override = '')
    if ($Override) { return $Override }
    if ($env:BOB_EAR_OUTBOX) { return $env:BOB_EAR_OUTBOX }
    $homeDir = ''
    if ($env:BOB_EAR_HOME) { $homeDir = $env:BOB_EAR_HOME }
    elseif ($env:BOB_HOME) { $homeDir = $env:BOB_HOME }
    if ($homeDir) {
        return (Join-Path $homeDir 'outbox.txt')
    }
    $procHome = Get-BobiverseEarHomeFromProcess
    if ($procHome) {
        return (Join-Path $procHome 'outbox.txt')
    }
    foreach ($cand in @(
            (Join-Path $env:USERPROFILE '.bobiverse\outbox.txt')
        )) {
        if ($cand -and (Test-Path -LiteralPath (Split-Path -Parent $cand))) {
            return $cand
        }
    }
    foreach ($root in @($env:BOB_INSTALL_ROOT)) {
        if (-not $root) { continue }
        $cand = Join-Path $root 'home\outbox.txt'
        if (Test-Path -LiteralPath (Split-Path -Parent $cand)) { return $cand }
    }
    throw 'ear outbox path unknown; pass -EarOutbox or set BOB_EAR_OUTBOX'
}

function Get-BobiverseEarHomeFromProcess {
    $best = $null
    foreach ($p in Get-CimInstance Win32_Process -ErrorAction SilentlyContinue) {
        $cl = [string]$p.CommandLine
        if (-not $cl) { continue }
        if ($cl -notmatch '(?i)(bob-ear\.exe|irc_agent\.py)') { continue }
        if ($cl -match '(?i)--home\s+"([^"]+)"') {
            $best = $Matches[1]
            continue
        }
        if ($cl -match "(?i)--home\s+'([^']+)'") {
            $best = $Matches[1]
            continue
        }
        if ($cl -match '(?i)--home\s+(\S+)') {
            $best = $Matches[1].Trim('"', "'")
        }
    }
  return $best
}

function Get-JeevesChairTracePath {
    param([string]$Override = '')
    if ($Override) { return $Override }
    if ($env:JEEVES_CMD_TRACE) { return $env:JEEVES_CMD_TRACE }
    $chairHome = ''
    if ($env:BOB_CHAIR_HOME) { $chairHome = $env:BOB_CHAIR_HOME }
    elseif ($env:JEEVES_HOME) { $chairHome = $env:JEEVES_HOME }
    elseif ($env:BOB_JEEVES_HOME) { $chairHome = $env:BOB_JEEVES_HOME }
    if (-not $chairHome) {
        $chairHome = Join-Path $env:USERPROFILE '.jeeves'
    }
    return (Join-Path $chairHome 'cmd-trace.log')
}

function Get-JeevesCmdTraceTailBytes {
    param([Parameter(Mandatory)][string]$Path)
    if (-not (Test-Path -LiteralPath $Path)) { return 0 }
    return ([System.IO.FileInfo]$Path).Length
}

function Read-JeevesCmdTraceNewRows {
    param(
        [Parameter(Mandatory)][string]$Path,
        [Parameter(Mandatory)][long]$AfterBytes,
        [Parameter(Mandatory)][string]$Verb,
        [string]$NickFilter = ''
    )
    if (-not (Test-Path -LiteralPath $Path)) { return @() }
    $fs = [System.IO.File]::Open($Path, [System.IO.FileMode]::Open, [System.IO.FileAccess]::Read, [System.IO.FileShare]::ReadWrite)
    try {
        if ($AfterBytes -gt 0 -and $fs.Length -gt $AfterBytes) {
            $null = $fs.Seek($AfterBytes, [System.IO.SeekOrigin]::Begin)
        }
        $sr = New-Object System.IO.StreamReader($fs, [System.Text.UTF8Encoding]::new($false))
        $text = $sr.ReadToEnd()
    }
    finally {
        $fs.Dispose()
    }
    $rows = @()
    foreach ($line in ($text -split "`n")) {
        $trim = ($line -replace "`r", '').TrimEnd()
        if (-not $trim) { continue }
        $row = Parse-JeevesCmdTraceLine -Line $trim
        if (-not $row) { continue }
        if ($row.Cmd -ne $Verb) { continue }
        if ($NickFilter -and ($row.Nick -ne $NickFilter)) { continue }
        $rows += $row
    }
    return $rows
}

function Format-JeevesEarPrivmsgLine {
    param(
        [Parameter(Mandatory)][string]$Target,
        [Parameter(Mandatory)][string]$Command
    )
    $tgt = $Target
    if ($tgt -notmatch '^[#@]') { $tgt = "#$tgt" }
    $body = ($Command -replace '\s+', ' ').Trim()
    return "PRIVMSG $tgt :$body"
}

function Invoke-JeevesEarCommandSelfTest {
    $fail = 0
    function Assert([bool]$ok, [string]$name) {
        if (-not $ok) {
            Write-Host "FAIL $name"
            $script:fail++
        }
    }
    $fixture = "2026-12-01 13:16:58`tbob-test`thelp`tsyntax: !focus [strict on|off]"
    $row = Parse-JeevesCmdTraceLine -Line $fixture
    Assert ($null -ne $row) 'parse-row'
    Assert ($row.Cmd -eq 'help') 'parse-cmd'
    Assert ($row.Reply -like 'syntax:*focus*') 'parse-reply'
    Assert ((Get-JeevesCommandVerb -Text '!help focus') -eq 'help') 'verb-help'
    Assert ((Get-JeevesCommandVerb -Text '!status') -eq 'status') 'verb-status'
    $line = Format-JeevesEarPrivmsgLine -Target '#bobiverse' -Command '!help focus'
    Assert ($line -eq 'PRIVMSG #bobiverse :!help focus') 'privmsg-format'
    if ($fail -gt 0) { exit 1 }
    Write-Host 'SELFTEST OK'
    exit 0
}

if ($SelfTest) {
    Invoke-JeevesEarCommandSelfTest
    return
}

$verb = Get-JeevesCommandVerb -Text $Command
$outbox = Get-JeevesEarOutboxPath -Override $EarOutbox
$tracePath = Get-JeevesChairTracePath -Override $Trace
$privmsg = Format-JeevesEarPrivmsgLine -Target $Target -Command $Command

if ($DryRun) {
    Write-Output $privmsg
    Write-Output ("dry_run=1 outbox=$outbox trace=$tracePath verb=$verb")
    exit 0
}

$before = Get-JeevesCmdTraceTailBytes -Path $tracePath
$helper = Join-Path $PSScriptRoot 'Add-BobiverseOutboxLine.ps1'
if (-not (Test-Path -LiteralPath $helper)) {
    throw "missing Add-BobiverseOutboxLine.ps1 beside $PSScriptRoot"
}
& $helper -Path $outbox -Line $privmsg

$deadline = [datetime]::UtcNow.AddSeconds([Math]::Max(1, $TimeoutSec))
$found = @()
while ([datetime]::UtcNow -lt $deadline) {
    $found = @(Read-JeevesCmdTraceNewRows -Path $tracePath -AfterBytes $before -Verb $verb)
    if ($found.Count -gt 0) { break }
    Start-Sleep -Milliseconds ([Math]::Max(50, $PollMs))
}

if ($found.Count -eq 0) {
    Write-Error ("cmd-trace: no new rows for verb=$verb within ${TimeoutSec}s (trace=$tracePath)")
}

foreach ($row in $found) {
    Write-Output $row.Reply
}
Write-Output ("trace_rows=$($found.Count) verb=$verb outbox=$outbox")
exit 0
