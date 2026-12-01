#Requires -Version 5.1
<#
.SYNOPSIS
  Fail-closed check that the current Windows seat can list C:\passwords.

.DESCRIPTION
  FR #10881: priority-mcp FR #848 live prepare proofs read CredMan / token files
  under C:\passwords. Cloud seats (marchhare-cloud*) and ircBob LocalSystem jobs
  fail when that folder ACL excludes the running principal.

  Delegates to common/scripts/bob_passwords_seat.py. Never prints secret bodies.

.EXAMPLE
  .\Assert-BobiversePasswordsSeatAccess.ps1
.EXAMPLE
  .\Assert-BobiversePasswordsSeatAccess.ps1 -Json
#>
[CmdletBinding()]
param(
    [string]$PasswordsDir = 'C:\passwords',
    [switch]$Json
)

$ErrorActionPreference = 'Stop'
$here = $PSScriptRoot
$py = Join-Path $here 'bob_passwords_seat.py'
if (-not (Test-Path -LiteralPath $py)) {
    Write-Error "missing bob_passwords_seat.py beside this script"
}

$argv = @('--dir', $PasswordsDir)
if ($Json) { $argv += '--json' }

& python $py @argv
$code = $LASTEXITCODE
if ($code -lt 0 -or $code -gt 1) {
    Write-Error "bob_passwords_seat.py failed (exit $code)"
}

if ($code -ne 0) {
    Write-Error 'Assert-BobiversePasswordsSeatAccess: C:\passwords not readable for this seat (FR #10881). Grant Read to SYSTEM / ircBob / cloud principal, or run live priority proofs interactively.'
}
Write-Host 'Assert-BobiversePasswordsSeatAccess: OK'
exit 0