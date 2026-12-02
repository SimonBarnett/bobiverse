# FR #11814: public /gitlocal and /mcp IIS forward probe.
param(
    [switch]$DryRun,
    [string]$InstallRoot = '',
    [string]$ChairHome = '',
    [string]$DigestHome = ''
)
& (Join-Path $PSScriptRoot 'Invoke-JeevesMonitorCheck.ps1') -Check gitlocal_mcp_forward -DryRun:$DryRun -InstallRoot $InstallRoot -ChairHome $ChairHome -DigestHome $DigestHome