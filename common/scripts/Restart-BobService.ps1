#Requires -Version 5.1
<#
.SYNOPSIS
  Restart ONE Bobiverse Windows service (Start Menu shortcut target). Self-elevates.
.DESCRIPTION
  Only ircJeeves, ircBob or Airc. Never BobIrcd/Ergo (the IRC server) - use a separate, deliberate step for that.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory)][ValidateSet('ircJeeves', 'ircBob', 'Airc')][string]$Service
)
$ErrorActionPreference = 'Stop'
$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $isAdmin) {
    Start-Process -FilePath 'powershell.exe' -Verb RunAs -Wait -ArgumentList @(
        '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$PSCommandPath`"", '-Service', $Service)
    return
}
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$common = Join-Path $here 'Bobiverse-Common.ps1'
if (Test-Path -LiteralPath $common) { . $common }
if ($Service -eq 'Airc' -and (Get-Command Invoke-BobiverseAircFleetServiceControl -ErrorAction SilentlyContinue)) {
    if (-not (Test-BobiverseAircFleetServicePresent)) { throw 'service Airc is not installed' }
    Invoke-BobiverseAircFleetServiceControl -Action 'restart'
    $st = Get-BobiverseAircFleetServiceState
    Write-Host "INFO restarted $Service -> $st"
    return
}
if (-not (Get-Service -Name $Service -ErrorAction SilentlyContinue)) { throw "service $Service is not installed" }
Restart-Service -Name $Service -Force
Write-Host "INFO restarted $Service -> $((Get-Service -Name $Service).Status)"