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
    [switch]$DryRun,
    [switch]$OperatorRun
)
$ErrorActionPreference = 'Stop'
if (-not $InstallRoot) { throw 'InstallRoot is required' }
$exe = Join-Path $InstallRoot $BinaryName
$rollback = Join-Path $InstallRoot 'home\ircBob-binpath.rollback'
$binPath = '"' + $exe + '" --mode service'
function Test-Elevated {
    $id = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object Security.Principal.WindowsPrincipal($id)
    return $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}
function Invoke-Plan([string]$text) {
    if ($DryRun) { Write-Output $text; return }
    throw "live SCM change refused without an explicit operator run (omit -DryRun only on the chair host)"
}
function Invoke-LiveCutover {
    if (-not (Test-Elevated)) { throw "elevation required" }
    if (-not (Test-Path -LiteralPath $exe)) { throw "missing exe" }
    $stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
    $bak = Join-Path $InstallRoot ("_hotpatch_" + $stamp + "-ear-net")
    New-Item -ItemType Directory -Force -Path $bak | Out-Null
    $reg = Join-Path $bak 'service-ircBob.reg'
    & reg.exe export 'HKLM\SYSTEM\CurrentControlSet\Services\ircBob' $reg /y | Out-Null
    if (-not (Test-Path -LiteralPath $reg)) { throw "service export failed" }
    $rb = Join-Path $bak 'ROLLBACK.ps1'
    $rbBody = "`$ErrorActionPreference = 'Stop'`r`nsc.exe stop " + $ServiceName + "`r`nsc.exe delete " + $ServiceName + "`r`nreg.exe import '" + $reg + "'`r`nsc.exe start " + $ServiceName + "`r`n"
    Set-Content -LiteralPath $rb -Value $rbBody -Encoding ascii
    $tokens = $null
    $parseErrors = $null
    $null = [System.Management.Automation.Language.Parser]::ParseFile($rb, [ref]$tokens, [ref]$parseErrors)
    if ($parseErrors) { throw "rollback script did not parse" }
    & sc.exe stop $ServiceName | Out-Null
    for ($i = 0; $i -lt 30; $i++) {
        $query = & sc.exe query $ServiceName 2>&1 | Out-String
        if ($query -match 'STOPPED' -or $query -match '1060') { break }
        Start-Sleep -Seconds 1
    }
    & sc.exe delete $ServiceName | Out-Null
    Start-Sleep -Seconds 2
    $quoted = '"' + $exe + '"'
    & sc.exe create $ServiceName binPath= $quoted start= auto | Out-Null
    & sc.exe failure $ServiceName reset= 86400 actions= restart/60000/restart/60000/restart/60000 | Out-Null
    $log = 'C:\ai\bob\home\logs\ear-net.log'
    if (Test-Path -LiteralPath $log) { Remove-Item -LiteralPath $log -Force -ErrorAction SilentlyContinue }
    & sc.exe start $ServiceName | Out-Null
    $joined = $false
    for ($i = 0; $i -lt 40; $i++) {
        $svc = Get-Service -Name $ServiceName -ErrorAction SilentlyContinue
        if ($svc -and $svc.Status -eq 'Running' -and (Test-Path -LiteralPath $log)) {
            $tail = Get-Content -LiteralPath $log -Tail 50 -ErrorAction SilentlyContinue
            if ($tail -match 'joined=yes') { $joined = $true; break }
        }
        Start-Sleep -Seconds 1
    }
    if (-not $joined) {
        & powershell.exe -NoProfile -File $rb
        throw "wss join was not logged"
    }
    Write-Output ("backup " + $bak)
    Write-Output ("started " + $exe)
    Write-Output "joined=yes"
}
switch ($Action) {
    'Cutover' {
        if (-not $CurrentBinPath) { throw 'CurrentBinPath is required so rollback can restore the Python ear' }
        if (-not $DryRun) {
            if (-not $OperatorRun) { throw "live SCM change refused without an explicit operator run (omit -DryRun only on the chair host)" }
            Invoke-LiveCutover
            return
        }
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
