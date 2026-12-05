#Requires -Version 5.1
<#
.SYNOPSIS
  Register the net8 chair as a Windows service. The binary is the service.
  This script does not call a service-wrapper executable.
#>
[CmdletBinding()]
param(
    [string]$InstallRoot = '',
    [string]$ServiceName = 'ircJeeves',
    [string]$BinaryName = 'jeeves-service.exe'
)
$ErrorActionPreference = 'Stop'
$configured = $env:JEEVES_CHAIR_HOST
if (-not $configured) { $configured = 'walrus' }
if ($env:COMPUTERNAME -ne $configured) {
    Write-Error "chair install refused on $env:COMPUTERNAME (JEEVES_CHAIR_HOST=$configured)"
    exit 4
}
if (-not $InstallRoot) { throw 'InstallRoot is required' }
$exe = Join-Path $InstallRoot $BinaryName
if (-not (Test-Path -LiteralPath $exe)) { throw "missing $exe" }
$binPath = "`"$exe`" --mode service"
$existing = Get-Service -Name $ServiceName -ErrorAction SilentlyContinue
if ($existing) {
    sc.exe config $ServiceName binPath= $binPath | Out-Null
} else {
    New-Service -Name $ServiceName -BinaryPathName $binPath -StartupType Automatic -DisplayName 'ircJeeves' | Out-Null
}
Write-Host "installed $ServiceName $binPath"
