#Requires -Version 5.1
<#
.SYNOPSIS
  Point the ircBob service at the net8 ear, or restore the previous binary path.
  The Service Control Manager starts bob-ear.exe. There is no service-wrapper executable.
#>
[CmdletBinding()]
param(
    [ValidateSet('Cutover', 'Rollback', 'Show')]
    [string]$Action = 'Show',
    [string]$InstallRoot = '',
    [string]$ServiceName = 'ircBob',
    [string]$BinaryName = 'bob-ear.exe',
    [string]$CurrentBinPath = '',
    [switch]$DryRun
)
$ErrorActionPreference = 'Stop'
if (-not $InstallRoot) { throw 'InstallRoot is required' }
$exe = Join-Path $InstallRoot $BinaryName
$rollback = Join-Path $InstallRoot 'home\ircBob-binpath.rollback'
$binPath = '"' + $exe + '" --mode service'
function Invoke-Plan([string]$text) {
    if ($DryRun) { Write-Output $text; return }
    throw "live SCM change refused without an explicit operator run (omit -DryRun only on the chair host)"
}
switch ($Action) {
    'Cutover' {
        if (-not $CurrentBinPath) { throw 'CurrentBinPath is required so rollback can restore the Python ear' }
        Invoke-Plan ("save " + $CurrentBinPath)
        Invoke-Plan ("stop " + $ServiceName)
        Invoke-Plan ("config " + $ServiceName + " binPath= " + $binPath)
        Invoke-Plan ("failure " + $ServiceName + " reset= 86400 actions= restart/60000/restart/60000/restart/60000")
        Invoke-Plan ("start " + $ServiceName)
        if (-not $DryRun) {
            New-Item -ItemType Directory -Force -Path (Split-Path $rollback) | Out-Null
            Set-Content -LiteralPath $rollback -Value $CurrentBinPath -Encoding ascii
        } else {
            Write-Output ("rollback-file " + $rollback)
        }
    }
    'Rollback' {
        if (-not $CurrentBinPath) { throw 'pass the saved binary path as CurrentBinPath' }
        Invoke-Plan ("stop " + $ServiceName)
        Invoke-Plan ("config " + $ServiceName + " binPath= " + $CurrentBinPath)
        Invoke-Plan ("start " + $ServiceName)
    }
    default {
        Write-Output ("service " + $ServiceName)
        Write-Output ("exe " + $exe)
    }
}
