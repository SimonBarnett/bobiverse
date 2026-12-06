#Requires -Version 5.1
<#
.SYNOPSIS
  Per-machine Grok Build CLI readiness for digest fleet machines (FR #11395).

.DESCRIPTION
  Verifies <InstallRoot>\tools\grok-build\agent.exe matches
  grok-build-cli.manifest.json and records that the Grok seat launcher is not
  grok.exe and not the Cursor CLI. One JSON object on stdout. Exit 0 when ok.

.PARAMETER InstallRoot
  Bob install root (default: parent of scripts).

.PARAMETER MachineId
  Digest machine id for the JSON record (default: env BOB_MACHINE_ID or hostname).

.EXAMPLE
  .\Assert-BobGrokBuildFleet.ps1
#>
[CmdletBinding()]
param(
    [string]$InstallRoot = '',
    [string]$MachineId = ''
)

$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
if (-not $InstallRoot) {
    $InstallRoot = Split-Path -Parent $here
}
$InstallRoot = [IO.Path]::GetFullPath($InstallRoot.Trim())
if (-not $MachineId) {
    $MachineId = [string]$env:BOB_MACHINE_ID
}
if (-not $MachineId) {
    $MachineId = [string]$env:COMPUTERNAME
}
$MachineId = ($MachineId -replace '[^A-Za-z0-9_-]+', '-').Trim('-_').ToLowerInvariant()

$py = $env:BOBIVERSE_PYTHON
if (-not $py) {
    $pyCmd = Get-Command python -ErrorAction SilentlyContinue
    if ($pyCmd) { $py = $pyCmd.Source }
}
if (-not $py) {
    $doc = @{
        ok      = $false
        check   = 'grok-build-fleet'
        machine = $MachineId
        error   = 'python-missing'
    }
    Write-Output ($doc | ConvertTo-Json -Compress -Depth 6)
    exit 2
}

$common = Join-Path (Split-Path -Parent $here) 'common\scripts'
if (-not (Test-Path -LiteralPath (Join-Path $common 'grok_build_cli.py'))) {
    $common = Join-Path (Split-Path -Parent (Split-Path -Parent $here)) 'common\scripts'
}
$mod = Join-Path $common 'grok_build_cli.py'

function Invoke-GrokBuildCliJson {
    param([string[]]$CliArgs)
    $out = & $py $mod @CliArgs 2>&1 | ForEach-Object { [string]$_ }
    $line = @($out | Where-Object { $_ -match '^\{' } | Select-Object -Last 1)
    if (-not $line) { throw 'no-json' }
    return ($line | ConvertFrom-Json)
}

try {
    $verify = Invoke-GrokBuildCliJson -CliArgs @('check', '--install-root', $InstallRoot)
    $seat = Invoke-GrokBuildCliJson -CliArgs @('seat-record', '--install-root', $InstallRoot)
    $ok = [bool]$verify.ok -and [bool]$seat.ok -and -not [bool]$seat.prohibited
    $payload = [ordered]@{
        ok               = $ok
        check            = 'grok-build-fleet'
        machine          = $MachineId
        install_root     = $InstallRoot
        grok_build_cli   = $verify
        seat_launcher    = $seat
    }
    if (-not $ok) {
        if ($seat.prohibited) {
            $payload.error = [string]$seat.error
        } elseif (-not $verify.ok) {
            $payload.error = [string]$verify.error
        } else {
            $payload.error = 'seat-launcher-not-ready'
        }
    }
    Write-Output ($payload | ConvertTo-Json -Compress -Depth 8)
    if ($ok) { exit 0 }
    exit 1
}
catch {
    $fail = @{
        ok      = $false
        check   = 'grok-build-fleet'
        machine = $MachineId
        error   = [string]$_.Exception.Message
    }
    Write-Output ($fail | ConvertTo-Json -Compress)
    exit 2
}